package org.votustel.companion.ui

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Build
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.Menu
import androidx.compose.material.icons.filled.Notifications
import androidx.compose.material.icons.filled.PhoneAndroid
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Star
import androidx.compose.material.icons.filled.Tune
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.material3.DrawerValue
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalDrawerSheet
import androidx.compose.material3.ModalNavigationDrawer
import androidx.compose.material3.NavigationDrawerItem
import androidx.compose.material3.NavigationDrawerItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.material3.rememberDrawerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import kotlinx.coroutines.launch
import org.votustel.companion.CompanionRepository

object Routes {
    const val DASHBOARD = "dashboard"
    const val DISCOVERY = "discovery"
    const val CONNECTED = "connected"
    const val SYSTEM = "system"
    const val SETTINGS = "settings"
    const val UPDATES = "updates"
    const val MESSAGES = "messages"
    const val DEVICES = "devices"
    const val APP_SETTINGS = "app_settings"
    const val ABOUT = "about"
}

private data class NavItem(val route: String, val label: String, val icon: ImageVector)

private val navItems = listOf(
    NavItem(Routes.DASHBOARD, "Dashboard", Icons.Default.Home),
    NavItem(Routes.DISCOVERY, "Device discovery", Icons.Default.Search),
    NavItem(Routes.CONNECTED, "Connected computer", Icons.Default.Star),
    NavItem(Routes.SYSTEM, "System information", Icons.Default.Info),
    NavItem(Routes.SETTINGS, "Settings management", Icons.Default.Tune),
    NavItem(Routes.UPDATES, "Update management", Icons.Default.Refresh),
    NavItem(Routes.MESSAGES, "Messages and notifications", Icons.Default.Notifications),
    NavItem(Routes.DEVICES, "Paired devices", Icons.Default.Lock),
    NavItem(Routes.APP_SETTINGS, "App settings", Icons.Default.Settings),
    NavItem(Routes.ABOUT, "About VOTUSTEL", Icons.Default.PhoneAndroid)
)

private const val DISCLAIMER = "SIMULATED telco branding, free non-commercial fan project, not affiliated with Vodafone, Optus or Telstra"

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun VotustelApp(repo: CompanionRepository) {
    val nav = rememberNavController()
    val drawerState = rememberDrawerState(DrawerValue.Closed)
    val scope = rememberCoroutineScope()
    val backStack by nav.currentBackStackEntryAsState()
    val route = backStack?.destination?.route ?: Routes.DASHBOARD
    val title = navItems.firstOrNull { it.route == route }?.label ?: "VOTUSTEL Companion"
    val context = LocalContext.current
    val permissionLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { }

    LaunchedEffect(Unit) {
        if (Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            permissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
        }
    }

    ModalNavigationDrawer(
        drawerState = drawerState,
        drawerContent = {
            ModalDrawerSheet(drawerContainerColor = Navy) {
                Column(Modifier.padding(20.dp).verticalScroll(rememberScrollState())) {
                    Text("VOTUSTEL", color = VotustelGreen, fontWeight = FontWeight.Black, fontSize = 28.sp, letterSpacing = 2.sp)
                    Text("Mobile Companion", color = InkLight, fontWeight = FontWeight.SemiBold)
                    Spacer(Modifier.height(12.dp))
                    HorizontalDivider(color = NavyMid)
                    Spacer(Modifier.height(8.dp))
                    navItems.forEach { item ->
                        NavigationDrawerItem(
                            label = { Text(item.label) },
                            selected = route == item.route,
                            icon = { Icon(item.icon, contentDescription = null) },
                            onClick = {
                                scope.launch { drawerState.close() }
                                if (route != item.route) {
                                    nav.navigate(item.route) { launchSingleTop = true }
                                }
                            },
                            colors = NavigationDrawerItemDefaults.colors(
                                selectedContainerColor = NavyMid,
                                selectedTextColor = VotustelGreen,
                                selectedIconColor = VotustelGreen,
                                unselectedTextColor = InkLight,
                                unselectedIconColor = InkMuted
                            ),
                            modifier = Modifier.padding(vertical = 1.dp)
                        )
                    }
                    Spacer(Modifier.height(16.dp))
                    Text(DISCLAIMER, color = InkMuted, fontSize = 11.sp, lineHeight = 15.sp)
                }
            }
        }
    ) {
        Scaffold(
            containerColor = NavyDeep,
            topBar = {
                CenterAlignedTopAppBar(
                    title = { Text(title, fontWeight = FontWeight.SemiBold, fontSize = 17.sp, textAlign = TextAlign.Center) },
                    navigationIcon = {
                        IconButton(onClick = { scope.launch { drawerState.open() } }) {
                            Icon(Icons.Default.Menu, contentDescription = "Open menu")
                        }
                    },
                    colors = TopAppBarDefaults.centerAlignedTopAppBarColors(
                        containerColor = NavyDeep,
                        titleContentColor = InkLight,
                        navigationIconContentColor = VotustelGreen
                    )
                )
            }
        ) { padding ->
            NavHost(navController = nav, startDestination = Routes.DASHBOARD, modifier = Modifier.padding(padding)) {
                composable(Routes.DASHBOARD) { DashboardScreen(repo) { nav.navigate(it) { launchSingleTop = true } } }
                composable(Routes.DISCOVERY) { DiscoveryScreen(repo) }
                composable(Routes.CONNECTED) { ConnectedScreen(repo) { nav.navigate(it) { launchSingleTop = true } } }
                composable(Routes.SYSTEM) { SystemInfoScreen(repo) }
                composable(Routes.SETTINGS) { SettingsScreen(repo) }
                composable(Routes.UPDATES) { UpdatesScreen(repo) }
                composable(Routes.MESSAGES) { MessagesScreen(repo) { nav.navigate(it) { launchSingleTop = true } } }
                composable(Routes.DEVICES) { PairedDevicesScreen(repo) }
                composable(Routes.APP_SETTINGS) { AppSettingsScreen(repo) }
                composable(Routes.ABOUT) { AboutScreen() }
            }
        }
    }

    PairingDialogs(repo) { nav.navigate(Routes.CONNECTED) { launchSingleTop = true } }
    val message by repo.uiMessage.collectAsStateWithLifecycle()
    message?.let { text ->
        AlertDialog(
            onDismissRequest = { repo.clearUiMessage() },
            containerColor = Navy,
            title = { Text("VOTUSTEL Companion", fontWeight = FontWeight.Bold) },
            text = { Text(text, color = InkLight) },
            confirmButton = { Button(onClick = { repo.clearUiMessage() }) { Text("OK") } }
        )
    }
}

@Composable
private fun CodeText(code: String) {
    Text(
        code.chunked(3).joinToString("  "),
        color = VotustelGreen,
        fontSize = 38.sp,
        fontWeight = FontWeight.Black,
        letterSpacing = 5.sp,
        textAlign = TextAlign.Center,
        modifier = Modifier.fillMaxWidth()
    )
}

@Composable
private fun PairingDialogs(repo: CompanionRepository, onOpenConnected: () -> Unit) {
    val state by repo.pairing.collectAsStateWithLifecycle()
    when (state.phase) {
        "connecting" -> AlertDialog(
            onDismissRequest = { repo.cancelPairing() },
            containerColor = Navy,
            title = { Text("Pairing", fontWeight = FontWeight.Bold) },
            text = { Text(state.message) },
            confirmButton = { TextButton(onClick = { repo.cancelPairing() }) { Text("Cancel pairing") } }
        )
        "code" -> AlertDialog(
            onDismissRequest = {},
            containerColor = Navy,
            title = { Text("Compare the pairing code", fontWeight = FontWeight.Bold) },
            text = {
                Column {
                    Text("${state.desktopName} • ${state.transport?.label ?: "local"}", color = InkMuted, fontSize = 13.sp)
                    Spacer(Modifier.height(14.dp))
                    CodeText(state.code)
                    Spacer(Modifier.height(14.dp))
                    Text("Check that the desktop shows this same six-digit code. Confirm only if both codes match. If they differ, cancel: another device may be intercepting the connection.", color = InkLight, fontSize = 14.sp, lineHeight = 20.sp)
                }
            },
            confirmButton = { Button(onClick = { repo.confirmPairingCode() }) { Text("Codes match, continue") } },
            dismissButton = { TextButton(onClick = { repo.cancelPairing() }) { Text("Cancel") } }
        )
        "waiting" -> AlertDialog(
            onDismissRequest = {},
            containerColor = Navy,
            title = { Text("Waiting for the desktop", fontWeight = FontWeight.Bold) },
            text = {
                Column {
                    CodeText(state.code)
                    Spacer(Modifier.height(14.dp))
                    Text("On the computer, run this command and approve the same code:", color = InkLight, fontSize = 14.sp)
                    Spacer(Modifier.height(6.dp))
                    Text("votustel-companion pair", color = VotustelGreen, fontWeight = FontWeight.Bold, fontSize = 15.sp)
                    Spacer(Modifier.height(10.dp))
                    Text("Keep this screen open. This phone is not connected yet and no pairing record is saved until the desktop approves.", color = InkMuted, fontSize = 13.sp, lineHeight = 18.sp)
                }
            },
            confirmButton = { TextButton(onClick = { repo.cancelPairing() }) { Text("Cancel") } }
        )
        "error" -> AlertDialog(
            onDismissRequest = { repo.dismissPairingResult() },
            containerColor = Navy,
            title = { Text("Pairing failed", fontWeight = FontWeight.Bold) },
            text = { Text(state.message, color = InkLight) },
            confirmButton = { Button(onClick = { repo.dismissPairingResult() }) { Text("Close") } }
        )
        "paired" -> AlertDialog(
            onDismissRequest = { repo.dismissPairingResult() },
            containerColor = Navy,
            title = { Text("Paired and connected", fontWeight = FontWeight.Bold) },
            text = { Text("${state.desktopName} is connected via ${state.transport?.label ?: "the local link"}. ${state.message}", color = InkLight) },
            confirmButton = {
                Button(onClick = {
                    repo.dismissPairingResult()
                    onOpenConnected()
                }) { Text("Open connected computer") }
            }
        )
    }
}
