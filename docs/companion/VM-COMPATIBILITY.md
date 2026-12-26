# Virtual machine compatibility

**No virtual machine, hypervisor or Bluetooth passthrough was tested for this release.** The desktop service is ordinary user-level Python and should not require special hardware on a physical VOTUSTEL Linux install. VM behaviour depends on the hypervisor and its network/USB settings.

## Wi-Fi / LAN in a VM

The service binds only to private IPv4 addresses inside the guest. The phone must be able to open a TCP connection to the guest's address on port 38465 and must be able to see mDNS if discovery is used.

### Bridged networking

- Give the VM a bridged adapter on the same LAN as the phone.
- The VM gets its own LAN address. Manual IP entry should use that address.
- mDNS between the phone and bridged VM depends on the VM network allowing multicast. If discovery fails, use manual IP.
- The host firewall and VM firewall must allow inbound TCP 38465 from the local LAN only.

### NAT networking

- In default NAT, the VM can reach the LAN but the phone cannot begin a connection to the VM. This is a limit of NAT, not a bug in the service.
- Add a host port-forward from a host LAN address, for example host TCP 38465 to guest TCP 38465. Do not forward it on a public/WAN interface.
- Manual IP entry on the phone must use the host's LAN address and the forwarded port.
- mDNS discovery will not usually cross NAT. Manual IP is required.
- The guest still verifies that the destination lies on its own private address. The port forward does not change the service binding inside the guest.
- Do not expose the forwarded port to the internet. There is no remote-access feature and no relay.

### Host-only or internal networks

A host-only network is not reachable from a phone unless the host routes it. Routing is outside this project and untested. Prefer bridged mode for a phone on the same LAN.

## Bluetooth in a VM

- Bluetooth requires a Bluetooth Classic adapter visible inside the guest and BlueZ running there.
- A USB Bluetooth adapter often needs explicit USB passthrough from the hypervisor to the guest. Some adapters reset or disconnect during passthrough. Support depends on the hypervisor and adapter.
- Built-in host Bluetooth generally cannot be shared with a guest at the same time. A separate USB adapter passed through is the usual approach.
- The guest adapter must support Bluetooth Classic RFCOMM, not only Bluetooth Low Energy.
- After passthrough, check `bluetoothctl list`, power the adapter on, make it discoverable, and test from another machine before trying the companion.
- Some hypervisors do not support USB passthrough or Bluetooth at all. In that case use Wi-Fi/LAN.

## What is not claimed

- Universal VM compatibility is not claimed.
- Bluetooth passthrough is not claimed to work on any named hypervisor.
- mDNS across bridged, NAT or host-only networks is not claimed.
- Port forwarding, firewall, routing and USB passthrough must be configured and tested by the user for the specific hypervisor and network.
- The ISO/package build was not run inside a VM for this release.
