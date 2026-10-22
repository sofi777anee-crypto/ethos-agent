package com.ethos.mobile

import android.content.Intent
import android.os.Bundle
import android.net.Uri
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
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
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

class MainActivity : ComponentActivity() {
    private lateinit var authController: AuthController

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        authController = AuthController(applicationContext)
        setContent {
            val authState by authController.state.collectAsState()
            EthosApp(
                authState = authState,
                onLogin = { server ->
                    authController.beginLogin(server) { url ->
                        startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
                    }
                },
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

private val Ink = Color(0xFF0B0D12)
private val Surface = Color(0xFF12151C)
private val SurfaceRaised = Color(0xFF191D26)
private val Border = Color(0xFF282E3A)
private val Muted = Color(0xFF8E97A8)
private val Accent = Color(0xFF9D8CFF)
private val AccentStrong = Color(0xFF7866F4)
private val Mint = Color(0xFF72E2C1)

private val EthosColors = darkColorScheme(
    background = Ink,
    surface = Surface,
    surfaceVariant = SurfaceRaised,
    primary = Accent,
    secondary = Mint,
    onBackground = Color(0xFFF4F6FA),
    onSurface = Color(0xFFF4F6FA),
    onSurfaceVariant = Muted,
    outline = Border,
)

@Composable
fun EthosApp(
    authState: AuthState,
    onLogin: (String) -> Unit,
    onLogout: () -> Unit,
) {
    MaterialTheme(colorScheme = EthosColors) {
        Surface(Modifier.fillMaxSize(), color = Ink) {
            when (authState) {
                is AuthState.SignedIn -> AppShell(auth = authState, onLogout = onLogout)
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
private fun AppShell(auth: AuthState.SignedIn, onLogout: () -> Unit) {
    var tab by remember { mutableStateOf(Tab.Chat) }
    var selectedSessionId by remember { mutableStateOf<String?>(null) }
    val sessionController = remember(auth.serverUrl, auth.tokens.accessToken) {
        MobileSessionController(auth.serverUrl, auth.tokens)
    }
    val sessionState by sessionController.state.collectAsState()
    LaunchedEffect(sessionController) { sessionController.load() }
    DisposableEffect(sessionController) { onDispose { sessionController.close() } }
    val sessions = (sessionState as? SessionState.Ready)?.sessions.orEmpty()
    BoxWithConstraints(Modifier.fillMaxSize()) {
        val compact = maxWidth < 700.dp
        Row(Modifier.fillMaxSize()) {
            if (!compact) SideRail(sessions, tab, onTab = { tab = it }, onSession = { id -> selectedSessionId = id; tab = Tab.Chat }, onLogout = onLogout)
            Column(Modifier.weight(1f).fillMaxHeight()) {
                TopBar(tab, compact, onMenu = {})
                Box(Modifier.weight(1f).fillMaxWidth()) {
                    when (tab) {
                        Tab.Chat -> ChatScreen(auth.serverUrl, auth.tokens, selectedSessionId)
                        Tab.Sessions -> SessionsScreen(
                            state = sessionState,
                            onOpen = { id -> selectedSessionId = id; tab = Tab.Chat },
                        )
                        Tab.Explore -> ExploreScreen()
                        Tab.Settings -> SettingsScreen(onLogout)
                    }
                }
                if (compact) BottomNav(tab, onTab = { tab = it })
            }
        }
    }
}

@Composable
private fun SideRail(sessions: List<RemoteSession>, tab: Tab, onTab: (Tab) -> Unit, onSession: (String) -> Unit, onLogout: () -> Unit) {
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
            IconButton(onClick = {}) { Icon(Icons.Outlined.MoreHoriz, null, tint = Muted) }
        }
        Button(
            onClick = { onTab(Tab.Chat) },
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
                Text(session.title, maxLines = 1, color = Color(0xFFD9DDE6), fontSize = 13.sp)
            }
        }
        Spacer(Modifier.weight(1f))
        Divider(color = Border)
        RailItem("الإعدادات", Icons.Outlined.Settings, tab == Tab.Settings) { onTab(Tab.Settings) }
        Row(Modifier.padding(16.dp).clickable(onClick = onLogout), verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(34.dp).clip(CircleShape).background(Color(0xFF394051)), contentAlignment = Alignment.Center) { Text("م", fontWeight = FontWeight.Bold) }
            Spacer(Modifier.width(10.dp)); Column { Text("حسابي", fontSize = 13.sp); Text("تسجيل الخروج", color = Muted, fontSize = 11.sp) }
        }
    }
}

@Composable
private fun RailItem(label: String, icon: androidx.compose.ui.graphics.vector.ImageVector, selected: Boolean, onClick: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 3.dp).clip(RoundedCornerShape(12.dp))
            .background(if (selected) Color(0x332F3650) else Color.Transparent).clickable(onClick = onClick).padding(12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(icon, null, tint = if (selected) Accent else Muted, modifier = Modifier.size(20.dp))
        Spacer(Modifier.width(12.dp)); Text(label, color = if (selected) Color.White else Muted, fontSize = 14.sp)
    }
}

@Composable
private fun TopBar(tab: Tab, compact: Boolean, onMenu: () -> Unit) {
    Row(Modifier.fillMaxWidth().height(68.dp).background(Ink).padding(horizontal = 18.dp), verticalAlignment = Alignment.CenterVertically) {
        if (compact) { IconButton(onClick = onMenu) { Icon(Icons.Outlined.Menu, null) }; Spacer(Modifier.width(4.dp)) }
        Text(tab.label, fontSize = 18.sp, fontWeight = FontWeight.SemiBold)
        Spacer(Modifier.weight(1f))
        IconButton(onClick = {}) { Icon(Icons.Outlined.Search, null, tint = Muted) }
        Box(Modifier.size(34.dp).clip(CircleShape).background(Color(0xFF394051)), contentAlignment = Alignment.Center) { Text("م", fontWeight = FontWeight.Bold) }
    }
}

@Composable
private fun BottomNav(tab: Tab, onTab: (Tab) -> Unit) {
    Row(Modifier.fillMaxWidth().background(Surface).navigationBarsPadding().padding(vertical = 8.dp), horizontalArrangement = Arrangement.SpaceEvenly) {
        listOf(Tab.Chat to Icons.Outlined.ChatBubbleOutline, Tab.Sessions to Icons.Outlined.History, Tab.Explore to Icons.Outlined.Explore, Tab.Settings to Icons.Outlined.Settings).forEach { (item, icon) ->
            Column(Modifier.clickable { onTab(item) }.padding(horizontal = 12.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                Icon(icon, null, tint = if (tab == item) Accent else Muted, modifier = Modifier.size(22.dp))
                Text(item.label, color = if (tab == item) Accent else Muted, fontSize = 10.sp)
            }
        }
    }
}

@Composable
private fun ChatScreen(serverUrl: String, tokens: com.ethos.mobile.bridge.EthosTokens, sessionId: String?) {
    var draft by remember { mutableStateOf("") }
    val controller = remember(serverUrl, tokens.accessToken, sessionId) {
        MobileChatController(serverUrl, tokens, sessionId)
    }
    val chatState by controller.state.collectAsState()
    DisposableEffect(controller) { onDispose { controller.close() } }
    Column(Modifier.fillMaxSize().padding(horizontal = 20.dp)) {
        if (chatState.messages.isEmpty()) {
            Column(Modifier.fillMaxWidth().weight(1f), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center) {
                Box(Modifier.size(62.dp).clip(RoundedCornerShape(19.dp)).background(Color(0x332F2A63)), contentAlignment = Alignment.Center) { Icon(Icons.Outlined.AutoAwesome, null, tint = Accent, modifier = Modifier.size(30.dp)) }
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
                items(chatState.messages) { message -> MessageBubble(message.fromUser, message.text, message.streaming) }
            }
        }
        if (chatState.typing || chatState.status.isNotBlank()) Text(chatState.status.ifBlank { "الوكيل يفكر…" }, color = Muted, fontSize = 12.sp, modifier = Modifier.padding(horizontal = 8.dp, vertical = 5.dp))
        Composer(draft = draft, enabled = chatState.connected && chatState.sessionId != null, onDraft = { draft = it }, onSend = {
            if (controller.send(draft)) draft = ""
        })
        Spacer(Modifier.height(12.dp))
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
        Surface(shape = RoundedCornerShape(18.dp), color = if (mine) Color(0xFF303A67) else SurfaceRaised, border = if (!mine) androidx.compose.foundation.BorderStroke(1.dp, Border) else null) {
            Text(text + if (streaming) " ▌" else "", Modifier.padding(horizontal = 16.dp, vertical = 12.dp), color = Color(0xFFF0F2F7), fontSize = 15.sp)
        }
    }
}

@Composable
private fun Composer(draft: String, enabled: Boolean, onDraft: (String) -> Unit, onSend: () -> Unit) {
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).background(SurfaceRaised).border(1.dp, Border, RoundedCornerShape(20.dp)).padding(12.dp)) {
        OutlinedTextField(value = draft, onValueChange = onDraft, enabled = enabled, modifier = Modifier.fillMaxWidth(), placeholder = { Text(if (enabled) "اكتب رسالتك إلى Ethos…" else "جار تجهيز الجلسة…", color = Muted) }, minLines = 2, maxLines = 6, colors = androidx.compose.material3.TextFieldDefaults.colors(focusedContainerColor = Color.Transparent, unfocusedContainerColor = Color.Transparent, focusedIndicatorColor = Color.Transparent, unfocusedIndicatorColor = Color.Transparent))
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClick = {}) { Icon(Icons.Outlined.UploadFile, null, tint = Muted) }
            IconButton(onClick = {}) { Icon(Icons.Outlined.Tune, null, tint = Muted) }
            Text("Ethos Agent", color = Muted, fontSize = 12.sp); Spacer(Modifier.weight(1f))
            IconButton(onClick = onSend, enabled = enabled && draft.isNotBlank(), modifier = Modifier.size(40.dp).clip(CircleShape).background(if (!enabled || draft.isBlank()) Border else AccentStrong)) { Icon(Icons.Outlined.ArrowUpward, null, tint = if (!enabled || draft.isBlank()) Muted else Color.White) }
        }
    }
}

@Composable
private fun SessionsScreen(state: SessionState, onOpen: (String?) -> Unit) {
    Column(Modifier.fillMaxSize().padding(horizontal = 24.dp)) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) { Text("كل الجلسات", fontSize = 25.sp, fontWeight = FontWeight.Bold); Spacer(Modifier.weight(1f)); Button(onClick = { onOpen(null) }, shape = RoundedCornerShape(12.dp)) { Icon(Icons.Outlined.Add, null); Spacer(Modifier.width(6.dp)); Text("جلسة جديدة") } }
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
            Box(Modifier.size(40.dp).clip(RoundedCornerShape(12.dp)).background(if (session.active) Color(0x333F3A80) else Color(0x332C7A6B)), contentAlignment = Alignment.Center) { Icon(if (session.active) Icons.Outlined.AutoAwesome else Icons.Outlined.ChatBubbleOutline, null, tint = if (session.active) Accent else Mint) }
            Spacer(Modifier.width(13.dp)); Column(Modifier.weight(1f)) { Text(session.title, fontWeight = FontWeight.SemiBold); Spacer(Modifier.height(4.dp)); Text(session.preview, color = Muted, maxLines = 1, fontSize = 13.sp) }
            Text(session.time, color = Muted, fontSize = 12.sp); Icon(Icons.Outlined.ChevronRight, null, tint = Muted)
        }
    }
}

@Composable
private fun ExploreScreen() {
    Column(Modifier.fillMaxSize().padding(24.dp)) {
        Text("استكشاف", fontSize = 26.sp, fontWeight = FontWeight.Bold); Spacer(Modifier.height(8.dp)); Text("أدوات ومهارات تساعدك على إنجاز المزيد.", color = Muted); Spacer(Modifier.height(24.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) { ExploreCard("تحليل الكود", "افهم أي مستودع بسرعة", Icons.Outlined.Code); ExploreCard("البحث", "اجمع المعلومات من المصادر", Icons.Outlined.Explore) }
        Spacer(Modifier.height(12.dp)); Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) { ExploreCard("الملفات", "أنشئ ونظم مخرجاتك", Icons.Outlined.FolderOpen); ExploreCard("التخصيص", "اضبط طريقة عمل الوكيل", Icons.Outlined.Tune) }
    }
}

@Composable
private fun ExploreCard(title: String, description: String, icon: androidx.compose.ui.graphics.vector.ImageVector) {
    Surface(Modifier.width(220.dp), shape = RoundedCornerShape(18.dp), color = SurfaceRaised, border = androidx.compose.foundation.BorderStroke(1.dp, Border)) { Column(Modifier.padding(18.dp)) { Icon(icon, null, tint = Accent, modifier = Modifier.size(24.dp)); Spacer(Modifier.height(18.dp)); Text(title, fontWeight = FontWeight.Bold); Spacer(Modifier.height(6.dp)); Text(description, color = Muted, fontSize = 13.sp) } }
}

@Composable
private fun SettingsScreen(onLogout: () -> Unit) {
    Column(Modifier.fillMaxSize().padding(24.dp)) {
        Text("الإعدادات", fontSize = 26.sp, fontWeight = FontWeight.Bold); Spacer(Modifier.height(8.dp)); Text("تحكم في تجربة Ethos وحسابك.", color = Muted); Spacer(Modifier.height(24.dp))
        SettingRow("الحساب", "معلومات الحساب وتسجيل الخروج", Icons.Outlined.Person)
        SettingRow("المظهر", "الوضع الداكن، اللغة، وحجم النص", Icons.Outlined.Tune)
        SettingRow("الخادم", "عنوان خادم Ethos والاتصال", Icons.Outlined.Settings)
        Spacer(Modifier.height(22.dp)); TextButton(onClick = onLogout) { Text("تسجيل الخروج", color = Color(0xFFFF8B98)) }
    }
}

@Composable
private fun SettingRow(title: String, subtitle: String, icon: androidx.compose.ui.graphics.vector.ImageVector) {
    Row(Modifier.fillMaxWidth().clickable {}.padding(vertical = 15.dp), verticalAlignment = Alignment.CenterVertically) { Icon(icon, null, tint = Accent); Spacer(Modifier.width(15.dp)); Column(Modifier.weight(1f)) { Text(title, fontWeight = FontWeight.SemiBold); Text(subtitle, color = Muted, fontSize = 13.sp) }; Icon(Icons.Outlined.ChevronRight, null, tint = Muted) }
}
