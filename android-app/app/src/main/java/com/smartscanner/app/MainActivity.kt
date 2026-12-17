package com.smartscanner.app

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.app.DownloadManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.provider.MediaStore
import android.view.View
import android.view.inputmethod.EditorInfo
import android.webkit.CookieManager
import android.webkit.URLUtil
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.content.FileProvider
import androidx.core.view.WindowInsetsControllerCompat
import com.smartscanner.app.databinding.ActivityMainBinding
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

class MainActivity : AppCompatActivity() {

    private lateinit var binding: ActivityMainBinding

    private var filePathCallback: ValueCallback<Array<Uri>>? = null
    private var cameraPhotoUri: Uri? = null
    private var pendingChooserParams: WebChromeClient.FileChooserParams? = null
    private var currentServerUrl: String = ""

    private val prefs by lazy {
        getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
    }

    private val fileChooserLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        val callback = filePathCallback
        filePathCallback = null
        if (callback == null) return@registerForActivityResult

        var results: Array<Uri>? = null
        if (result.resultCode == Activity.RESULT_OK) {
            val data = result.data
            val clipData = data?.clipData
            if (clipData != null && clipData.itemCount > 0) {
                results = Array(clipData.itemCount) { i -> clipData.getItemAt(i).uri }
            } else if (data?.data != null) {
                results = arrayOf(data.data!!)
            } else if (cameraPhotoUri != null) {
                results = arrayOf(cameraPhotoUri!!)
            }
        }
        callback.onReceiveValue(results)
        cameraPhotoUri = null
    }

    private val cameraPermissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) {
        val params = pendingChooserParams
        pendingChooserParams = null
        launchFileChooser(params)
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        binding = ActivityMainBinding.inflate(layoutInflater)
        setContentView(binding.root)

        WindowInsetsControllerCompat(window, window.decorView).isAppearanceLightStatusBars = false

        configureWebView()
        configureSetupPanel()
        configureBackNavigation()

        val savedUrl = prefs.getString(KEY_SERVER_URL, "")?.trim().orEmpty()
        val initialUrl = savedUrl.ifEmpty { BuildConfig.DEFAULT_SERVER_URL.trim() }

        if (initialUrl.isEmpty()) {
            showSetupOverlay(
                title = getString(R.string.setup_title),
                message = getString(R.string.setup_subtitle),
                showRetry = false
            )
        } else {
            loadServerUrl(initialUrl)
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun configureWebView() {
        val cookieManager = CookieManager.getInstance()
        cookieManager.setAcceptCookie(true)
        cookieManager.setAcceptThirdPartyCookies(binding.webView, true)

        binding.webView.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            databaseEnabled = true
            allowFileAccess = true
            allowContentAccess = true
            loadWithOverviewMode = true
            useWideViewPort = true
            cacheMode = WebSettings.LOAD_DEFAULT
            mixedContentMode = WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE
            userAgentString = "$userAgentString SmartScannerApp/${BuildConfig.VERSION_NAME}"
        }

        binding.swipeRefresh.setColorSchemeResources(R.color.primary)
        binding.swipeRefresh.setOnRefreshListener {
            if (currentServerUrl.isNotEmpty()) {
                binding.webView.reload()
            } else {
                binding.swipeRefresh.isRefreshing = false
            }
        }

        binding.webView.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(
                view: WebView?,
                request: WebResourceRequest?
            ): Boolean {
                val targetUri = request?.url ?: return false
                val scheme = targetUri.scheme?.lowercase(Locale.ROOT) ?: return false

                if (scheme != "http" && scheme != "https") {
                    openExternal(targetUri)
                    return true
                }

                val baseHost = Uri.parse(currentServerUrl).host
                if (!baseHost.isNullOrEmpty() && targetUri.host != baseHost) {
                    openExternal(targetUri)
                    return true
                }
                return false
            }

            override fun onPageFinished(view: WebView?, url: String?) {
                binding.swipeRefresh.isRefreshing = false
                binding.progressBar.visibility = View.GONE
                CookieManager.getInstance().flush()
            }

            override fun onReceivedError(
                view: WebView?,
                request: WebResourceRequest?,
                error: WebResourceError?
            ) {
                if (request?.isForMainFrame == true) {
                    binding.swipeRefresh.isRefreshing = false
                    binding.progressBar.visibility = View.GONE
                    val reason = error?.description?.toString() ?: "Unable to reach server"
                    showSetupOverlay(
                        title = "Connection failed",
                        message = "Could not connect to $currentServerUrl ($reason). Check your connection or update the server URL.",
                        showRetry = true
                    )
                }
            }
        }

        binding.webView.webChromeClient = object : WebChromeClient() {
            override fun onProgressChanged(view: WebView?, newProgress: Int) {
                if (newProgress in 1..99) {
                    binding.progressBar.visibility = View.VISIBLE
                    binding.progressBar.progress = newProgress
                } else {
                    binding.progressBar.visibility = View.GONE
                }
            }

            override fun onShowFileChooser(
                webView: WebView?,
                filePathCallback: ValueCallback<Array<Uri>>?,
                fileChooserParams: FileChooserParams?
            ): Boolean {
                this@MainActivity.filePathCallback?.onReceiveValue(null)
                this@MainActivity.filePathCallback = filePathCallback

                val hasCamera = ContextCompat.checkSelfPermission(
                    this@MainActivity,
                    Manifest.permission.CAMERA
                ) == PackageManager.PERMISSION_GRANTED

                if (!hasCamera) {
                    pendingChooserParams = fileChooserParams
                    cameraPermissionLauncher.launch(Manifest.permission.CAMERA)
                } else {
                    launchFileChooser(fileChooserParams)
                }
                return true
            }
        }

        binding.webView.setDownloadListener { url, userAgent, contentDisposition, mimeType, _ ->
            try {
                val request = DownloadManager.Request(Uri.parse(url))
                val cookies = CookieManager.getInstance().getCookie(url)
                if (!cookies.isNullOrEmpty()) {
                    request.addRequestHeader("Cookie", cookies)
                }
                request.addRequestHeader("User-Agent", userAgent)
                request.setMimeType(mimeType)
                val filename = URLUtil.guessFileName(url, contentDisposition, mimeType)
                request.setTitle(filename)
                request.setDescription("Downloading from Smart Scanner")
                request.setNotificationVisibility(
                    DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED
                )
                request.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, filename)

                val dm = getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
                dm.enqueue(request)
                Toast.makeText(this, "Downloading $filename", Toast.LENGTH_SHORT).show()
            } catch (e: Exception) {
                openExternal(Uri.parse(url))
            }
        }
    }

    private fun launchFileChooser(params: WebChromeClient.FileChooserParams?) {
        val captureIntent = Intent(MediaStore.ACTION_IMAGE_CAPTURE)
        var cameraIntentToAdd: Intent? = null
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA) ==
            PackageManager.PERMISSION_GRANTED &&
            captureIntent.resolveActivity(packageManager) != null
        ) {
            try {
                val photoFile = createTempImageFile()
                val uri = FileProvider.getUriForFile(
                    this,
                    "${BuildConfig.APPLICATION_ID}.fileprovider",
                    photoFile
                )
                cameraPhotoUri = uri
                captureIntent.putExtra(MediaStore.EXTRA_OUTPUT, uri)
                captureIntent.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION)
                cameraIntentToAdd = captureIntent
            } catch (_: Exception) {
                cameraPhotoUri = null
            }
        }

        val contentIntent = params?.createIntent() ?: Intent(Intent.ACTION_GET_CONTENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "image/*"
        }

        val chooserIntent = Intent(Intent.ACTION_CHOOSER).apply {
            putExtra(Intent.EXTRA_INTENT, contentIntent)
            putExtra(Intent.EXTRA_TITLE, "Select or capture memo photo")
            if (cameraIntentToAdd != null) {
                putExtra(Intent.EXTRA_INITIAL_INTENTS, arrayOf(cameraIntentToAdd))
            }
        }

        try {
            fileChooserLauncher.launch(chooserIntent)
        } catch (e: Exception) {
            filePathCallback?.onReceiveValue(null)
            filePathCallback = null
            Toast.makeText(this, "Unable to open file picker", Toast.LENGTH_SHORT).show()
        }
    }

    private fun createTempImageFile(): File {
        val timestamp = SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(Date())
        return File.createTempFile("MEMO_${timestamp}_", ".jpg", cacheDir)
    }

    private fun configureSetupPanel() {
        binding.connectButton.setOnClickListener {
            submitServerUrl()
        }
        binding.retryButton.setOnClickListener {
            if (currentServerUrl.isNotEmpty()) {
                loadServerUrl(currentServerUrl)
            }
        }
        binding.serverUrlInput.setOnEditorActionListener { _, actionId, _ ->
            if (actionId == EditorInfo.IME_ACTION_GO) {
                submitServerUrl()
                true
            } else {
                false
            }
        }
    }

    private fun submitServerUrl() {
        val raw = binding.serverUrlInput.text?.toString()?.trim().orEmpty()
        if (raw.isEmpty()) {
            binding.serverUrlInput.error = "Enter a valid server URL"
            return
        }
        val normalized = if (raw.startsWith("http://") || raw.startsWith("https://")) {
            raw.trimEnd('/')
        } else {
            "https://${raw.trimEnd('/')}"
        }
        prefs.edit().putString(KEY_SERVER_URL, normalized).apply()
        loadServerUrl(normalized)
    }

    private fun loadServerUrl(url: String) {
        currentServerUrl = url.trimEnd('/')
        binding.setupOverlay.visibility = View.GONE
        binding.webView.loadUrl(currentServerUrl)
    }

    private fun showSetupOverlay(title: String, message: String, showRetry: Boolean) {
        binding.setupTitle.text = title
        binding.setupMessage.text = message
        binding.serverUrlInput.setText(currentServerUrl)
        binding.retryButton.visibility = if (showRetry) View.VISIBLE else View.GONE
        binding.setupOverlay.visibility = View.VISIBLE
    }

    private fun configureBackNavigation() {
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (binding.setupOverlay.visibility == View.VISIBLE && currentServerUrl.isNotEmpty()) {
                    binding.setupOverlay.visibility = View.GONE
                    return
                }
                if (binding.webView.canGoBack()) {
                    binding.webView.goBack()
                } else {
                    isEnabled = false
                    onBackPressedDispatcher.onBackPressed()
                }
            }
        })
    }

    private fun openExternal(uri: Uri) {
        try {
            startActivity(Intent(Intent.ACTION_VIEW, uri))
        } catch (_: Exception) {
            Toast.makeText(this, "Cannot open link", Toast.LENGTH_SHORT).show()
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        binding.webView.saveState(outState)
    }

    override fun onRestoreInstanceState(savedInstanceState: Bundle) {
        super.onRestoreInstanceState(savedInstanceState)
        binding.webView.restoreState(savedInstanceState)
    }

    companion object {
        private const val PREFS_NAME = "smart_scanner_prefs"
        private const val KEY_SERVER_URL = "server_url"
    }
}
