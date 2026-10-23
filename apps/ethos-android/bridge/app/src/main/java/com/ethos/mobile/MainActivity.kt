package com.ethos.mobile

import android.content.Intent
import android.os.Bundle
import android.net.Uri
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.ArrowUpward
import androidx.compose.material.icons.outlined.AutoAwesome
import androidx.compose.material.icons.outlined.ChatBubbleOutline
import androidx.compose.material.icons.outlined.ChevronRight
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.Code
import androidx.compose.material.icons.outlined.Explore
import androidx.compose.material.icons.outlined.FolderOpen
import androidx.compose.material.icons.outlined.History
import androidx.compose.material.icons.outlined.Menu
import androidx.compose.material.icons.outlined.MoreHoriz
import androidx.compose.material.icons.outlined.Person
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material.icons.outlined.Settings
import androidx.compose.material.icons.outlined.Tune
import androidx.compose.material.icons.outlined.UploadFile
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Divider
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.platform.LocalContext

class MainActivity : ComponentActivity() {
    private lateinit var authController: AuthController

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        authController = AuthController(applicationContext)
        setContent {
            val authState by authController.state.collectAsState()
            val refreshState by authController.refreshState.collectAsState()
            EthosApp(
                authState = authState,
                refreshState = refreshState,
                onLogin = { server ->
                    authController.beginLogin(server) { url ->
                        startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
                    }
                },
                onRefresh = authController::refresh,
                onLogout = authController::signOut,
            )
        }
        intent?.data?.let(authController::handleCallback)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        intent.data?.let(authController::handleCallback)
    }

    override fun onDestroy() {
        authController.close()
        super.onDestroy()
    }
}

private val Ink = Color(0xFFF7F8FC)
private val Surface = Color(0xFFFFFFFF)
private val SurfaceRaised = Color(0xFFF1F3F8)
private val Border = Color(0xFFDCE1EA)
private val Muted = Color(0xFF687386)
private val Accent = Color(0xFF7564E8)
private val AccentStrong = Color(0xFF5D4BD6)
private val Mint = Color(0xFF168A72)

private val EthosColors = lightColorScheme(
    background = Ink,
    surface = Surface,
    surfaceVariant = SurfaceRaised,
    primary = Accent,
    secondary = Mint,
    onBackground = Color(0xFF171A21),
    onSurface = Color(0xFF171A21),
    onSurfaceVariant = Muted,
    outline = Border,
)

@Composable
fun EthosApp(
    authState: AuthState,
    refreshState: RefreshState,
    onLogin: (String) -> Unit,
    onRefresh: () -> Unit,
    onLogout: () -> Unit,
) {
    MaterialTheme(colorScheme = EthosColors) {
        Surface(Modifier.fillMaxSize(), color = Ink) {
            when (authState) {
                is AuthState.SignedIn -> AppShell(
                    auth = authState,
                    refreshState = refreshState,
                    onRefresh = onRefresh,
                    onLogout = onLogout,
                )
                is AuthState.Exchanging, AuthState.Starting -> LoginScreen(
                    serverUrl = "",
                    authState = authState,
                    onContinue = onLogin,
                )
                is AuthState.WaitingForBrowser -> LoginScreen(
                    serverUrl = authState.serverUrl,
                    authState = authState,
                    onContinue = onLogin,
                )
                is AuthState.Error -> LoginScreen(
                    serverUrl = "",
                    authState = authState,
                    onContinue = onLogin,
                )
                AuthState.SignedOut -> LoginScreen(
                    serverUrl = "",
                    authState = authState,
                    onContinue = onLogin,
                )
            }
        }
    }
}

private enum class Tab(val label: String) { Chat("المحادثة"), Sessions("الجلسات"), Explore("استكشاف"), Settings("الإعدادات") }

@Composable
private fun LoginScreen(
    serverUrl: String,
    authState: AuthState,
    onContinue: (String) -> Unit,
) {
    var server by remember(serverUrl) { mutableStateOf(serverUrl) }
    val busy = authState is AuthState.Starting || authState is AuthState.Exchanging
    val message = when (authState) {
        is AuthState.Error -> authState.message
        is AuthState.WaitingForBrowser -> "أكمل تسجيل الدخول في المتصفح ثم عد إلى التطبيق"
        is AuthState.Exchanging -> "جار التحقق من الحساب وتأمين الجلسة…"
        is AuthState.Starting -> "جار تجهيز تسجيل الدخول الآمن…"
        else -> "تسجيل دخول آمن عبر متصفح النظام مع حماية PKCE"
    }
    Box(Modifier.fillMaxSize().background(Ink), contentAlignment = Alignment.Center) {
        Column(
            modifier = Modifier.width(420.dp).padding(28.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Box(
                Modifier.size(72.dp).clip(RoundedCornerShape(22.dp)).background(AccentStrong),
                contentAlignment = Alignment.Center,
            ) { Icon(Icons.Outlined.AutoAwesome, null, tint = Color.White, modifier = Modifier.size(34.dp)) }
            Spacer(Modifier.height(24.dp))
            Text("مرحباً بك في Ethos", style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
            Spacer(Modifier.height(8.dp))
            Text("وكيلك الذكي للعمل، التحليل، وبناء الأفكار.", color = Muted, textAlign = TextAlign.Center)
            Spacer(Modifier.height(28.dp))
            OutlinedTextField(
                value = server,
                onValueChange = { server = it },
                modifier = Modifier.fillMaxWidth(),
                singleLine = true,
                enabled = !busy,
                label = { Text("عنوان خادم Ethos") },
                placeholder = { Text("https://your-ethos-server.example") },
            )
            Spacer(Modifier.height(14.dp))
            Button(
                onClick = { onContinue(server) },
                modifier = Modifier.fillMaxWidth().height(54.dp),
                shape = RoundedCornerShape(16.dp),
                enabled = !busy && server.isNotBlank(),
                colors = ButtonDefaults.buttonColors(containerColor = AccentStrong),
            ) { Text(if (busy) "جار المعالجة…" else "تسجيل الدخول إلى Ethos", fontWeight = FontWeight.SemiBold) }
            Spacer(Modifier.height(12.dp))
            Text(message, color = if (authState is AuthState.Error) Color(0xFFFF8B98) else Muted, fontSize = 12.sp, textAlign = TextAlign.Center)
        }
    }
}

@Composable
private fun AppShell(
    auth: AuthState.SignedIn,
    refreshState: RefreshState,
    onRefresh: () -> Unit,
    onLogout: () -> Unit,
) {
    var tab by remember { mutableStateOf(Tab.Chat) }
    var menuExpanded by remember { mutableStateOf(false) }
    val context = LocalContext.current
    val preferences = remember { context.getSharedPreferences("ethos_mobile_app", android.content.Context.MODE_PRIVATE) }
    var selectedSessionId by rememberSaveable { mutableStateOf(preferences.getString("last_session_id", null)) }
    fun selectSession(id: String?) {
        selectedSessionId = id
        preferences.edit().apply {
            if (id.isNullOrBlank()) remove("last_session_id") else putString("last_session_id", id)
        }.apply()
    }
    val sessionController = remember(auth.serverUrl, auth.tokens.accessToken) {
        MobileSessionController(auth.serverUrl, auth.tokens)
    }
    val exploreController = remember(auth.serverUrl, auth.tokens.accessToken) {
        MobileExploreController(auth.serverUrl, auth.tokens)
    }
    val sessionState by sessionController.state.collectAsState()
    val exploreState by exploreController.state.collectAsState()
    LaunchedEffect(sessionController) { sessionController.load() }
    LaunchedEffect(exploreController) { exploreController.load() }
    DisposableEffect(sessionController) { onDispose { sessionController.close() } }
    DisposableEffect(exploreController) { onDispose { exploreController.close() } }
    val sessions = (sessionState as? SessionState.Ready)?.sessions.orEmpty()
    BoxWithConstraints(Modifier.fillMaxSize()) {
        val compact = maxWidth < 700.dp
        Row(Modifier.fillMaxSize()) {
            if (!compact) SideRail(sessions, tab, onTab = { tab = it }, onNewChat = { selectSession(null); tab = Tab.Chat }, onSession = { id -> selectSession(id); tab = Tab.Chat }, onLogout = onLogout)
            Column(Modifier.weight(1f).fillMaxHeight()) {
                TopBar(tab, compact, onMenu = { menuExpanded = true }, onSearch = { tab = Tab.Sessions })
                DropdownMenu(
                    expanded = menuExpanded,
                    onDismissRequest = { menuExpanded = false },
                ) {
                    Tab.values().forEach { item ->
                        DropdownMenuItem(
                            text = { Text(item.label) },
                            onClick = { if (item == Tab.Chat) selectSession(null); tab = item; menuExpanded = false },
                        )
                    }
                }
                Box(Modifier.weight(1f).fillMaxWidth()) {
                    when (tab) {
                        Tab.Chat -> ChatScreen(
                            auth.serverUrl,
                            auth.tokens,
                            selectedSessionId,
                            onSessionChanged = { id -> selectSession(id); sessionController.load() },
                        )
                        Tab.Sessions -> SessionsScreen(
                            state = sessionState,
                            onOpen = { id -> selectSession(id); tab = Tab.Chat },
                            onRefresh = { sessionController.load() },
                        )
                        Tab.Explore -> ExploreScreen(state = exploreState, onRefresh = { exploreController.load() })
                        Tab.Settings -> SettingsScreen(
                            auth = auth,
                            connectionStatus = when (sessionState) {
                                SessionState.Loading -> "جار التحقق من الاتصال…"
                                is SessionState.Ready -> "متصل بالخادم"
                                is SessionState.Error -> "تعذر الاتصال بالخادم"
                            },
                            refreshState = refreshState,
                            onRefresh = onRefresh,
                            onLogout = onLogout,
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun SideRail(sessions: List<RemoteSession>, tab: Tab, onTab: (Tab) -> Unit, onNewChat: () -> Unit, onSession: (String) -> Unit, onLogout: () -> Unit) {
    Column(
        Modifier.width(260.dp).fillMaxHeight().background(Surface).border(1.dp, Border),
    ) {
        Row(Modifier.padding(20.dp), verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(34.dp).clip(RoundedCornerShape(10.dp)).background(AccentStrong), contentAlignment = Alignment.Center) {
                Icon(Icons.Outlined.AutoAwesome, null, tint = Color.White, modifier = Modifier.size(19.dp))
            }
            Spacer(Modifier.width(11.dp))
            Text("Ethos", fontSize = 20.sp, fontWeight = FontWeight.Bold)
            Spacer(Modifier.weight(1f))
            IconButton(onClick = { onTab(Tab.Settings) }) { Icon(Icons.Outlined.MoreHoriz, null, tint = Muted) }
        }
        Button(
            onClick = onNewChat,
            modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp).height(48.dp),
            shape = RoundedCornerShape(14.dp),
            colors = ButtonDefaults.buttonColors(containerColor = AccentStrong),
        ) { Icon(Icons.Outlined.Add, null); Spacer(Modifier.width(8.dp)); Text("محادثة جديدة") }
        Spacer(Modifier.height(20.dp))
        RailItem("المحادثة", Icons.Outlined.ChatBubbleOutline, tab == Tab.Chat) { onTab(Tab.Chat) }
        RailItem("الجلسات", Icons.Outlined.History, tab == Tab.Sessions) { onTab(Tab.Sessions) }
        RailItem("استكشاف", Icons.Outlined.Explore, tab == Tab.Explore) { onTab(Tab.Explore) }
        Spacer(Modifier.height(18.dp))
        Text("جلساتك الأخيرة", color = Muted, fontSize = 12.sp, modifier = Modifier.padding(horizontal = 22.dp, vertical = 8.dp))
        sessions.take(4).forEach { session ->
            Row(Modifier.fillMaxWidth().clickable { onSession(session.id) }.padding(horizontal = 20.dp, vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Outlined.ChatBubbleOutline, null, tint = Muted, modifier = Modifier.size(17.dp))
                Spacer(Modifier.width(10.dp))
                Text(session.title, maxLines = 1, color = Color(0xFF303746), fontSize = 13.sp)
            }
        }
        Spacer(Modifier.weight(1f))
        Divider(color = Border)
        RailItem("الإعدادات", Icons.Outlined.Settings, tab == Tab.Settings) { onTab(Tab.Settings) }
        Row(Modifier.padding(16.dp).clickable(onClick = onLogout), verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(34.dp).clip(CircleShape).background(SurfaceRaised), contentAlignment = Alignment.Center) { Text("م", fontWeight = FontWeight.Bold) }
            Spacer(Modifier.width(10.dp)); Column { Text("حسابي", fontSize = 13.sp); Text("تسجيل الخروج", color = Muted, fontSize = 11.sp) }
        }
    }
}

@Composable
private fun RailItem(label: String, icon: androidx.compose.ui.graphics.vector.ImageVector, selected: Boolean, onClick: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 3.dp).clip(RoundedCornerShape(12.dp))
            .background(if (selected) Color(0x1A7564E8) else Color.Transparent).clickable(onClick = onClick).padding(12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(icon, null, tint = if (selected) Accent else Muted, modifier = Modifier.size(20.dp))
        Spacer(Modifier.width(12.dp)); Text(label, color = if (selected) Color(0xFF171A21) else Muted, fontSize = 14.sp)
    }
}

@Composable
private fun TopBar(tab: Tab, compact: Boolean, onMenu: () -> Unit, onSearch: () -> Unit) {
    Row(Modifier.fillMaxWidth().height(68.dp).background(Surface).padding(horizontal = 18.dp), verticalAlignment = Alignment.CenterVertically) {
        if (compact) { IconButton(onClick = onMenu) { Icon(Icons.Outlined.Menu, null) }; Spacer(Modifier.width(4.dp)) }
        Text(tab.label, fontSize = 18.sp, fontWeight = FontWeight.SemiBold)
        Spacer(Modifier.weight(1f))
        IconButton(onClick = onSearch) { Icon(Icons.Outlined.Search, contentDescription = "بحث في الجلسات", tint = Muted) }
        Box(Modifier.size(34.dp).clip(CircleShape).background(SurfaceRaised), contentAlignment = Alignment.Center) { Text("م", fontWeight = FontWeight.Bold) }
    }
}

@Composable
private fun ChatScreen(
    serverUrl: String,
    tokens: com.ethos.mobile.bridge.EthosTokens,
    sessionId: String?,
    onSessionChanged: (String) -> Unit,
) {
    var draft by remember { mutableStateOf("") }
    var clarifyDraft by remember { mutableStateOf("") }
    val context = LocalContext.current
    val controller = remember(serverUrl, tokens.accessToken, sessionId) {
        MobileChatController(context, serverUrl, tokens, sessionId, onSessionChanged)
    }
    val filePicker = androidx.activity.compose.rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri -> uri?.let(controller::attachFile) }
    val chatState by controller.state.collectAsState()
    DisposableEffect(controller) { onDispose { controller.close() } }
    Column(Modifier.fillMaxSize().imePadding().navigationBarsPadding().padding(horizontal = 20.dp)) {
        if (chatState.messages.isEmpty()) {
            Column(Modifier.fillMaxWidth().weight(1f), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center) {
                Box(Modifier.size(62.dp).clip(RoundedCornerShape(19.dp)).background(Color(0x147564E8)), contentAlignment = Alignment.Center) { Icon(Icons.Outlined.AutoAwesome, null, tint = Accent, modifier = Modifier.size(30.dp)) }
                Spacer(Modifier.height(18.dp)); Text("كيف يمكنني مساعدتك؟", fontSize = 27.sp, fontWeight = FontWeight.Bold)
                Spacer(Modifier.height(8.dp)); Text("اطلب مني التحليل، التخطيط، البحث، أو تنفيذ المهام.", color = Muted)
                Spacer(Modifier.height(28.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Suggestion("حلل هذا المشروع", Icons.Outlined.Code) { draft = "حلل هذا المشروع" }
                    Suggestion("ضع خطة عمل", Icons.Outlined.Tune) { draft = "ضع خطة عمل" }
                }
                if (chatState.error != null) { Spacer(Modifier.height(18.dp)); Text(chatState.error!!, color = Color(0xFFFF8B98), fontSize = 12.sp) }
            }
        } else {
            LazyColumn(Modifier.weight(1f).fillMaxWidth(), contentPadding = PaddingValues(vertical = 12.dp), verticalArrangement = Arrangement.spacedBy(18.dp)) {
                if (chatState.tools.isNotEmpty()) item { ToolProgressCard(chatState.tools) }
                items(chatState.messages) { message -> MessageBubble(message.fromUser, message.text, message.streaming) }
            }
        }
        if (chatState.approval != null) ApprovalCard(chatState.approval!!, onChoice = { controller.respondApproval(it) })
        if (chatState.clarify != null) ClarifyCard(chatState.clarify!!, clarifyDraft, { clarifyDraft = it }, { if (controller.respondClarify(clarifyDraft)) clarifyDraft = "" })
        if (chatState.typing || chatState.status.isNotBlank()) Text(chatState.status.ifBlank { "الوكيل يفكر…" }, color = Muted, fontSize = 12.sp, modifier = Modifier.padding(horizontal = 8.dp, vertical = 5.dp))
        Composer(draft = draft, enabled = chatState.connected && chatState.sessionId != null, attachments = chatState.attachments, uploading = chatState.uploading, onPickFile = { filePicker.launch("*/*") }, onDraft = { draft = it }, onSend = {
            if (controller.send(draft)) draft = ""
        })
        Spacer(Modifier.height(12.dp))
    }
}

@Composable
private fun ToolProgressCard(tools: List<ToolActivity>) {
    Surface(Modifier.fillMaxWidth(), shape = RoundedCornerShape(16.dp), color = SurfaceRaised, border = androidx.compose.foundation.BorderStroke(1.dp, Border)) {
        Column(Modifier.padding(15.dp)) {
            Text("نشاط الوكيل", fontWeight = FontWeight.Bold)
            tools.takeLast(5).forEach { tool ->
                Row(Modifier.padding(top = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                    Icon(if (tool.running) Icons.Outlined.AutoAwesome else Icons.Outlined.Code, null, tint = if (tool.failed) Color(0xFFC62828) else Accent, modifier = Modifier.size(18.dp))
                    Spacer(Modifier.width(9.dp)); Column { Text(tool.name, fontWeight = FontWeight.SemiBold, fontSize = 13.sp); Text(if (tool.running) "جار التنفيذ…" else tool.detail.ifBlank { "اكتمل التنفيذ" }, color = Muted, fontSize = 12.sp, maxLines = 2) }
                }
            }
        }
    }
}

@Composable
private fun ApprovalCard(request: PendingApproval, onChoice: (String) -> Unit) {
    Surface(Modifier.fillMaxWidth(), shape = RoundedCornerShape(16.dp), color = Color(0xFFFFF8E1), border = androidx.compose.foundation.BorderStroke(1.dp, Color(0xFFE8C766))) {
        Column(Modifier.padding(15.dp)) {
            Text("موافقتك مطلوبة", fontWeight = FontWeight.Bold, color = Color(0xFF6D5200))
            Spacer(Modifier.height(5.dp)); Text(request.description, color = Color(0xFF4B3A00), fontSize = 13.sp)
            request.command?.takeIf { it.isNotBlank() }?.let { Text(it, color = Color(0xFF4B3A00), fontSize = 12.sp, modifier = Modifier.padding(top = 7.dp)) }
            Row(Modifier.padding(top = 10.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = { onChoice("allow") }, colors = ButtonDefaults.buttonColors(containerColor = AccentStrong), shape = RoundedCornerShape(10.dp)) { Text("السماح") }
                TextButton(onClick = { onChoice("deny") }) { Text("رفض", color = Color(0xFFC62828)) }
            }
        }
    }
}

@Composable
private fun ClarifyCard(request: PendingClarify, value: String, onValue: (String) -> Unit, onSend: () -> Unit) {
    Surface(Modifier.fillMaxWidth(), shape = RoundedCornerShape(16.dp), color = Surface, border = androidx.compose.foundation.BorderStroke(1.dp, Border)) {
        Column(Modifier.padding(14.dp)) {
            Text("يحتاج الوكيل إلى توضيح", fontWeight = FontWeight.Bold); Spacer(Modifier.height(5.dp)); Text(request.question, color = Muted, fontSize = 13.sp)
            Spacer(Modifier.height(8.dp)); Row(verticalAlignment = Alignment.CenterVertically) { OutlinedTextField(value, onValue, Modifier.weight(1f), singleLine = true, placeholder = { Text("اكتب التوضيح…") }); Spacer(Modifier.width(7.dp)); IconButton(onClick = onSend, enabled = value.isNotBlank()) { Icon(Icons.Outlined.ArrowUpward, "إرسال", tint = Accent) } }
        }
    }
}

@Composable
private fun Suggestion(label: String, icon: androidx.compose.ui.graphics.vector.ImageVector, onClick: () -> Unit) {
    Surface(onClick = onClick, shape = RoundedCornerShape(14.dp), color = SurfaceRaised, border = androidx.compose.foundation.BorderStroke(1.dp, Border)) {
        Row(Modifier.padding(horizontal = 14.dp, vertical = 11.dp), verticalAlignment = Alignment.CenterVertically) { Icon(icon, null, tint = Accent, modifier = Modifier.size(17.dp)); Spacer(Modifier.width(8.dp)); Text(label, fontSize = 13.sp) }
    }
}

@Composable
private fun MessageBubble(mine: Boolean, text: String, streaming: Boolean = false) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = if (mine) Arrangement.End else Arrangement.Start) {
        Surface(shape = RoundedCornerShape(18.dp), color = if (mine) Color(0xFFE8E4FF) else SurfaceRaised, border = if (!mine) androidx.compose.foundation.BorderStroke(1.dp, Border) else null) {
            Text(text + if (streaming) " ▌" else "", Modifier.padding(horizontal = 16.dp, vertical = 12.dp), color = Color(0xFF171A21), fontSize = 15.sp)
        }
    }
}

@Composable
private fun Composer(draft: String, enabled: Boolean, attachments: List<UploadedFile>, uploading: Boolean, onPickFile: () -> Unit, onDraft: (String) -> Unit, onSend: () -> Unit) {
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).background(SurfaceRaised).border(1.dp, Border, RoundedCornerShape(20.dp)).padding(12.dp)) {
        OutlinedTextField(value = draft, onValueChange = onDraft, enabled = enabled, modifier = Modifier.fillMaxWidth(), placeholder = { Text(if (enabled) "اكتب رسالتك إلى Ethos…" else "جار تجهيز الجلسة…", color = Muted) }, minLines = 2, maxLines = 6, colors = androidx.compose.material3.TextFieldDefaults.colors(focusedContainerColor = Color.Transparent, unfocusedContainerColor = Color.Transparent, focusedIndicatorColor = Color.Transparent, unfocusedIndicatorColor = Color.Transparent))
        if (uploading) Text("جار رفع الملف…", color = Muted, fontSize = 12.sp, modifier = Modifier.padding(horizontal = 8.dp))
        if (attachments.isNotEmpty()) Text(attachments.joinToString("، ") { it.name }, color = Accent, fontSize = 12.sp, maxLines = 1, modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp))
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClick = onPickFile, enabled = enabled && !uploading) { Icon(Icons.Outlined.UploadFile, null, tint = Muted) }
            Text("Ethos Agent", color = Muted, fontSize = 12.sp); Spacer(Modifier.weight(1f))
            IconButton(onClick = onSend, enabled = enabled && draft.isNotBlank(), modifier = Modifier.size(40.dp).clip(CircleShape).background(if (!enabled || draft.isBlank()) Border else AccentStrong)) { Icon(Icons.Outlined.ArrowUpward, null, tint = if (!enabled || draft.isBlank()) Muted else Color.White) }
        }
    }
}

@Composable
private fun SessionsScreen(state: SessionState, onOpen: (String?) -> Unit, onRefresh: () -> Unit) {
    Column(Modifier.fillMaxSize().padding(horizontal = 24.dp)) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text("كل الجلسات", fontSize = 25.sp, fontWeight = FontWeight.Bold)
            Spacer(Modifier.weight(1f))
            TextButton(onClick = onRefresh) { Text("تحديث") }
            Button(onClick = { onOpen(null) }, shape = RoundedCornerShape(12.dp)) { Icon(Icons.Outlined.Add, null); Spacer(Modifier.width(6.dp)); Text("جلسة جديدة") }
        }
        Spacer(Modifier.height(8.dp)); Text("كل محادثاتك ونتائج عمل الوكيل في مكان واحد.", color = Muted)
        Spacer(Modifier.height(22.dp))
        when (state) {
            SessionState.Loading -> Text("جار تحميل الجلسات…", color = Muted)
            is SessionState.Error -> Text(state.message, color = Color(0xFFFF8B98))
            is SessionState.Ready -> if (state.sessions.isEmpty()) {
                Text("لا توجد جلسات محفوظة بعد. ابدأ محادثة جديدة.", color = Muted)
            } else {
                LazyColumn(verticalArrangement = Arrangement.spacedBy(10.dp)) { items(state.sessions) { SessionCard(it, onOpen) } }
            }
        }
    }
}

@Composable
private fun SessionCard(session: RemoteSession, onOpen: (String) -> Unit) {
    Surface(onClick = { onOpen(session.id) }, shape = RoundedCornerShape(17.dp), color = SurfaceRaised, border = androidx.compose.foundation.BorderStroke(1.dp, Border)) {
        Row(Modifier.fillMaxWidth().padding(17.dp), verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(40.dp).clip(RoundedCornerShape(12.dp)).background(if (session.active) Color(0x147564E8) else Color(0x14168A72)), contentAlignment = Alignment.Center) { Icon(if (session.active) Icons.Outlined.AutoAwesome else Icons.Outlined.ChatBubbleOutline, null, tint = if (session.active) Accent else Mint) }
            Spacer(Modifier.width(13.dp)); Column(Modifier.weight(1f)) { Text(session.title, fontWeight = FontWeight.SemiBold); Spacer(Modifier.height(4.dp)); Text(session.preview, color = Muted, maxLines = 1, fontSize = 13.sp) }
            Text(session.time, color = Muted, fontSize = 12.sp); Icon(Icons.Outlined.ChevronRight, null, tint = Muted)
        }
    }
}

@Composable
private fun ExploreScreen(state: ExploreState, onRefresh: () -> Unit) {
    Column(Modifier.fillMaxSize().padding(24.dp)) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text("استكشاف", fontSize = 26.sp, fontWeight = FontWeight.Bold)
                Spacer(Modifier.height(8.dp)); Text("بيانات وقدرات متاحة من خادم Ethos المتصل.", color = Muted)
            }
            TextButton(onClick = onRefresh) { Text("تحديث") }
        }
        Spacer(Modifier.height(20.dp))
        when (state) {
            ExploreState.Loading -> Text("جار تحميل قدرات Ethos…", color = Muted)
            is ExploreState.Error -> {
                Text("تعذر تحميل بيانات الاستكشاف", fontWeight = FontWeight.Bold)
                Spacer(Modifier.height(6.dp)); Text(state.message, color = Color(0xFFC62828), fontSize = 13.sp)
                Spacer(Modifier.height(12.dp)); Button(onClick = onRefresh) { Text("إعادة المحاولة") }
            }
            is ExploreState.Ready -> {
                val data = state.data
                ExploreSummaryCard(data)
                Spacer(Modifier.height(14.dp))
                ExploreDataSection("المهارات", "${data.skills.size} مهارات متاحة", data.skills, Icons.Outlined.Tune)
                ExploreDataSection("الأدوات", "${data.tools.size} مجموعات أدوات", data.tools, Icons.Outlined.Code)
                ExploreDataSection("المشاريع", "${data.projects.size} مشاريع مكتشفة", data.projects, Icons.Outlined.FolderOpen)
            }
        }
    }
}

@Composable
private fun ExploreSummaryCard(data: ExploreSnapshot) {
    Surface(Modifier.fillMaxWidth(), shape = RoundedCornerShape(18.dp), color = Surface, border = androidx.compose.foundation.BorderStroke(1.dp, Border)) {
        Column(Modifier.padding(18.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.size(42.dp).clip(RoundedCornerShape(13.dp)).background(Color(0x147564E8)), contentAlignment = Alignment.Center) { Icon(Icons.Outlined.AutoAwesome, null, tint = Accent) }
                Spacer(Modifier.width(12.dp)); Column { Text("النموذج الحالي", color = Muted, fontSize = 12.sp); Text(data.modelName, fontWeight = FontWeight.Bold) }
            }
            Spacer(Modifier.height(14.dp)); Text("${data.modelCount} نماذج متاحة في كتالوج الخادم", color = Muted, fontSize = 13.sp)
        }
    }
}

@Composable
private fun ExploreDataSection(title: String, subtitle: String, items: List<ExploreItem>, icon: androidx.compose.ui.graphics.vector.ImageVector) {
    Surface(Modifier.fillMaxWidth(), shape = RoundedCornerShape(18.dp), color = SurfaceRaised, border = androidx.compose.foundation.BorderStroke(1.dp, Border)) {
        Column(Modifier.padding(17.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) { Icon(icon, null, tint = Accent, modifier = Modifier.size(21.dp)); Spacer(Modifier.width(10.dp)); Column { Text(title, fontWeight = FontWeight.Bold); Text(subtitle, color = Muted, fontSize = 12.sp) } }
            if (items.isEmpty()) Text("لا توجد عناصر متاحة حاليا.", color = Muted, fontSize = 13.sp, modifier = Modifier.padding(top = 13.dp))
            else items.take(4).forEach { item ->
                Row(Modifier.fillMaxWidth().padding(top = 13.dp), verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.size(7.dp).clip(CircleShape).background(Accent))
                    Spacer(Modifier.width(10.dp)); Column { Text(item.title, fontWeight = FontWeight.SemiBold, fontSize = 13.sp); Text(item.description, color = Muted, fontSize = 12.sp, maxLines = 1) }
                }
            }
            if (items.size > 4) Text("+ ${items.size - 4} عناصر أخرى", color = Accent, fontSize = 12.sp, modifier = Modifier.padding(top = 12.dp))
        }
    }
    Spacer(Modifier.height(10.dp))
}

@Composable
private fun SettingsScreen(
    auth: AuthState.SignedIn,
    connectionStatus: String,
    refreshState: RefreshState,
    onRefresh: () -> Unit,
    onLogout: () -> Unit,
) {
    Column(Modifier.fillMaxSize().padding(24.dp)) {
        Text("الإعدادات", fontSize = 26.sp, fontWeight = FontWeight.Bold)
        Spacer(Modifier.height(8.dp))
        Text("تحكم في حسابك واتصال تطبيق Ethos.", color = Muted)
        Spacer(Modifier.height(24.dp))

        Surface(
            Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(18.dp),
            color = Surface,
            border = androidx.compose.foundation.BorderStroke(1.dp, Border),
        ) {
            Column(Modifier.padding(18.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.size(48.dp).clip(CircleShape).background(Color(0x147564E8)), contentAlignment = Alignment.Center) {
                        Icon(Icons.Outlined.Person, null, tint = Accent, modifier = Modifier.size(25.dp))
                    }
                    Spacer(Modifier.width(13.dp))
                    Column(Modifier.weight(1f)) {
                        Text(auth.tokens.userId ?: "حساب Ethos", fontWeight = FontWeight.Bold)
                        Text(auth.tokens.provider ?: "مزود المصادقة الأساسي", color = Muted, fontSize = 13.sp)
                    }
                }
                Spacer(Modifier.height(16.dp))
                SettingsInfoRow("الخادم", auth.serverUrl, Icons.Outlined.Settings)
                SettingsInfoRow("الحالة", connectionStatus, Icons.Outlined.AutoAwesome)
                SettingsInfoRow("المظهر", "الوضع الفاتح", Icons.Outlined.Tune)
            }
        }

        Spacer(Modifier.height(16.dp))
        Surface(
            Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(18.dp),
            color = SurfaceRaised,
            border = androidx.compose.foundation.BorderStroke(1.dp, Border),
        ) {
            Column(Modifier.padding(18.dp)) {
                Text("جلسة الدخول", fontWeight = FontWeight.Bold)
                Spacer(Modifier.height(5.dp))
                Text(
                    when (refreshState) {
                        RefreshState.Idle -> "يمكنك تجديد رمز الدخول عند الحاجة."
                        RefreshState.Working -> "جار تجديد رمز الدخول بأمان…"
                        RefreshState.Success -> "تم تجديد رمز الدخول بنجاح."
                        is RefreshState.Error -> refreshState.message
                    },
                    color = if (refreshState is RefreshState.Error) Color(0xFFC62828) else Muted,
                    fontSize = 13.sp,
                )
                Spacer(Modifier.height(12.dp))
                Button(
                    onClick = onRefresh,
                    enabled = refreshState != RefreshState.Working,
                    shape = RoundedCornerShape(12.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = AccentStrong),
                ) { Text(if (refreshState == RefreshState.Working) "جار التجديد…" else "تجديد رمز الدخول") }
            }
        }

        Spacer(Modifier.height(18.dp))
        TextButton(onClick = onLogout) { Text("تسجيل الخروج وتغيير الخادم", color = Color(0xFFC62828)) }
    }
}

@Composable
private fun SettingsInfoRow(title: String, value: String, icon: androidx.compose.ui.graphics.vector.ImageVector) {
    Row(Modifier.fillMaxWidth().padding(top = 12.dp), verticalAlignment = Alignment.CenterVertically) {
        Icon(icon, null, tint = Accent, modifier = Modifier.size(19.dp))
        Spacer(Modifier.width(12.dp))
        Column(Modifier.weight(1f)) {
            Text(title, fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
            Text(value, color = Muted, fontSize = 12.sp, maxLines = 2)
        }
    }
}
