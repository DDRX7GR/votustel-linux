package org.votustel.companion.net

import android.annotation.SuppressLint
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothDevice
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import androidx.core.content.ContextCompat
import org.votustel.companion.model.PeerDevice
import org.votustel.companion.model.TransportKind
import java.nio.charset.StandardCharsets

/** Local discovery only: mDNS on the LAN and Bluetooth Classic discovery. */
class DiscoveryManager(private val context: Context) {
    private val nsd: NsdManager? = context.getSystemService(Context.NSD_SERVICE) as? NsdManager
    private var wifiListener: NsdManager.DiscoveryListener? = null
    private var btReceiver: BroadcastReceiver? = null
    private val bluetoothAdapter: BluetoothAdapter?
        get() = (context.getSystemService(Context.BLUETOOTH_SERVICE) as? android.bluetooth.BluetoothManager)?.adapter

    @SuppressLint("MissingPermission")
    fun startWifi(onFound: (PeerDevice) -> Unit, onFinished: () -> Unit, onError: (String) -> Unit) {
        val manager = nsd ?: run { onError("Local network discovery is not available on this phone."); onFinished(); return }
        stopWifi()
        val listener = object : NsdManager.DiscoveryListener {
            override fun onDiscoveryStarted(regType: String) = Unit
            override fun onServiceFound(serviceInfo: NsdServiceInfo) {
                if (!serviceInfo.serviceType.startsWith(MDNS_SERVICE)) return
                try {
                    manager.resolveService(serviceInfo, object : NsdManager.ResolveListener {
                        override fun onResolveFailed(info: NsdServiceInfo, errorCode: Int) = Unit
                        override fun onServiceResolved(info: NsdServiceInfo) {
                            val host = info.host?.hostAddress ?: return
                            if (host.contains(':')) return // IPv4 only in this release
                            val attributes = info.attributes
                            val id = attributes["id"]?.toString(StandardCharsets.UTF_8) ?: (host + ":" + info.port)
                            val name = attributes["name"]?.toString(StandardCharsets.UTF_8)
                                ?: info.serviceName.removePrefix("VOTUSTEL ").ifBlank { info.serviceName }
                            onFound(PeerDevice(id = id, name = "VOTUSTEL $name", transport = TransportKind.WIFI, host = host, port = info.port, desktopId = id))
                        }
                    })
                } catch (_: Exception) {
                    // Resolve can fail if discovery stopped at the same moment. Ignore this one entry.
                }
            }
            override fun onServiceLost(serviceInfo: NsdServiceInfo) = Unit
            override fun onDiscoveryStopped(serviceType: String) { onFinished() }
            override fun onStartDiscoveryFailed(serviceType: String, errorCode: Int) {
                onError("Wi-Fi discovery could not start. You can still enter the desktop IP by hand.")
                onFinished()
            }
            override fun onStopDiscoveryFailed(serviceType: String, errorCode: Int) { onFinished() }
        }
        wifiListener = listener
        try {
            manager.discoverServices(MDNS_SERVICE, NsdManager.PROTOCOL_DNS_SD, listener)
        } catch (e: Exception) {
            wifiListener = null
            onError("Wi-Fi discovery could not start. Enter the desktop IP by hand instead.")
            onFinished()
        }
    }

    fun stopWifi() {
        val listener = wifiListener ?: return
        wifiListener = null
        try {
            nsd?.stopServiceDiscovery(listener)
        } catch (_: Exception) {
        }
    }

    @SuppressLint("MissingPermission")
    fun startBluetooth(onFound: (PeerDevice) -> Unit, onFinished: () -> Unit, onError: (String) -> Unit) {
        val adapter = bluetoothAdapter
        if (adapter == null) {
            onError("This phone has no Bluetooth adapter. Use Wi-Fi/LAN instead.")
            onFinished()
            return
        }
        if (!adapter.isEnabled) {
            onError("Bluetooth is off. Turn it on, then scan again.")
            onFinished()
            return
        }
        stopBluetooth()
        val receiver = object : BroadcastReceiver() {
            override fun onReceive(ctx: Context?, intent: Intent?) {
                when (intent?.action) {
                    BluetoothDevice.ACTION_FOUND -> {
                        val device: BluetoothDevice? = intent.getParcelableExtra(BluetoothDevice.EXTRA_DEVICE)
                        val name = try { device?.name } catch (_: SecurityException) { null }
                        val address = try { device?.address } catch (_: SecurityException) { null }
                        if (name != null && address != null && name.startsWith("VOTUSTEL", ignoreCase = true)) {
                            onFound(PeerDevice(id = address, name = name, transport = TransportKind.BLUETOOTH, mac = address))
                        }
                    }
                    BluetoothAdapter.ACTION_DISCOVERY_FINISHED -> {
                        stopBluetooth()
                        onFinished()
                    }
                }
            }
        }
        btReceiver = receiver
        try {
            ContextCompat.registerReceiver(
                context, receiver,
                IntentFilter().apply {
                    addAction(BluetoothDevice.ACTION_FOUND)
                    addAction(BluetoothAdapter.ACTION_DISCOVERY_FINISHED)
                },
                ContextCompat.RECEIVER_EXPORTED
            )
            adapter.cancelDiscovery()
            if (!adapter.startDiscovery()) {
                stopBluetooth()
                onError("Bluetooth discovery could not start. Check Nearby devices permission and Bluetooth settings.")
                onFinished()
            }
        } catch (e: SecurityException) {
            btReceiver = null
            try { context.unregisterReceiver(receiver) } catch (_: Exception) {}
            onError("Nearby devices permission is needed to scan Bluetooth. Grant it and try again.")
            onFinished()
        }
    }

    fun stopBluetooth() {
        try {
            bluetoothAdapter?.cancelDiscovery()
        } catch (_: SecurityException) {
        }
        val receiver = btReceiver ?: return
        btReceiver = null
        try {
            context.unregisterReceiver(receiver)
        } catch (_: Exception) {
        }
    }

    fun stopAll() {
        stopWifi()
        stopBluetooth()
    }
}
