# Vendor Home Assistant package review (2026-11-30)

Source: operator-supplied aecc_HA.zip downloaded from the AEC Cloud app's HA link,
https://cdn.shuoxd.com/Aecc/HA/aecc_HA.zip.
Archive SHA-256: 548787a29c6b546847082ad4daead93925df25871b14dd9922429c3ee1bc3960.
Contained files dated June 9–11, 2025: aecc_cloud_plugin.zip,
aecc_local_plugin.zip, aecc-ha-panel.mjs and AECC HA Integration Guide.pdf
(9 pages). Both Python custom integrations declare version 1.1.0.
Static source review only; no vendor code installed, executed or copied into
this repository. No explicit license file found in either nested archive;
redistribution permission not established. Do not commit vendor packages,
Git metadata or bundled frontend code.

## Cloud findings

Source: aecc_cloud_plugin/const.py, hub.py, config_flow.py,
device_entity_manager.py, __init__.py. Same mobile API origin and login fields
as our verified client. Vendor uses aiohttp and cookies, POST
/energy/getHomeCountData with plantId only (not yet verified for our device);
POST /device/getDeviceBySn with deviceType, time, sn and Accept-Language: en-US.
The plugin requests current day then discards chartMap; past-day support is
not established. GET /aiSystem/getAiSystemByPlantId with plantId is a candidate
read-only route, untested. GET /device/getDeviceAllListByPlantId appears only
in commented code. Neither is part of our live contract.

Vendor hub recognizes exact values Please login, Chinese login-required text,
and string result code 10000; schedules login every eight hours. It returns
None after re-login rather than replaying the failed call. Our live result=0
is authoritative; vendor hub's result==1 check is inconsistent with our
observations. Do not copy that check or assume the eight-hour schedule is
server TTL. Vendor polling cycle is 10 seconds with plant list, summary,
device details and AI query; this is not proof of rate limits. Keep our
conservative intervals and bounded renewal. Additional rejection signals
are candidates for synthetic tests, not verified live behavior.
Vendor source includes write routes /device/setDeviceParam and
/energyProduct/setEnergyProductSwitch. Do not invoke them or implement
control in the read-only gateway. No verified settings-read route, cutoff SOC
or usable capacity found. batteryDayDischargeElec is a candidate energy
counter (prior capture contained zero); validate units and semantics.
The vendor code can log full replies and identifiers; do not replicate.

## Local findings

Source: aecc_local_plugin/manifest.json, config_flow.py, __init__.py,
tcp_client.py, tcp_manager.py, sensor.py and coordinator.py.
mDNS service type _http._tcp.local.; service name prefix SXD-mDNS-IF.
TXT keys s_sn (identifier), s_ip (address), s_type (local device type),
s_port (TCP port). Setup uses s_ip/s_port, not necessarily the SRV port.
The local type map is not the cloud deviceType namespace; do not infer
compatibility from numeric value 55. No proof that SP100-12000-48/datalogger
firmware 2.0.6.1.9 advertises this service.

Read-only protocol: raw TCP (not HTTP), UTF-8 JSON object terminated by LF.
Get=EnergyParameter, SerialNumber=1 (request sequence, incremented by vendor),
CommandSource=Web. Response parsed as JSON; no TLS or authentication in
reviewed local transport. Vendor config sets 10-second polling.
SSumInfoList maps MeterTotalActivePower, TotalPVPower, TotalPVChargePower,
TotalACChargePower, TotalSmartLoadElectricalPower, AverageBatteryAverageSOC,
TotalBatteryOutputPower, TotalGridOutputPower, TotalBackUpPower.
Also PlugInfoList, ChargerInfoList, HotInfoList. Do not infer signed power,
units or individual inverter mapping until actual capture. Vendor also
supports write command SubDeviceControl; excluded from our read-only scope.

Local implementation limitations: connection timeout does not bound reads;
unbounded receive buffer, incomplete JSON handling, shared stream not locked
for entire transaction. Sensor stores initial item and reads that item rather
than updated coordinator data; invalid/missing values become zero.
No need to adopt these behaviors. Our own client should have total deadline,
response size cap, serialized transactions and null preservation.

## Next investigation (before implementation)

1. From a trusted host on the same VLAN as the logger, run
   avahi-browse -rt _http._tcp and look for SXD-mDNS-IF.
   Verify address and port against DHCP/router/device; redact serials.
   If no service, check mDNS/VLAN filtering and known logger address;
   do not conclude incompatibility from discovery failure alone.
2. At a confirmed endpoint, perform one bounded read-only EnergyParameter
   request. No Set operations, no public exposure. Capture privately, redact
   identifiers, share only relevant schema/values. Do not install vendor
   integration in production solely to inspect it.
3. If supported, design optional standalone local source preserving current
   MQTT/DB/HA/MyHome contracts, provenance, freshness and source-specific
   availability. Do not automatically merge inconsistent power signs or
   invent fallback rules. Cloud remains needed for unverified history.
4. If unsupported, continue the planned historical cloud work.
   Investigate official developer API separately; do not infer permissions,
   rate limits or hardware support from a downloadable HA plugin.

## LAN investigation (2026-11-30)

Operator confirmed IP reachability across routed IoT VLAN (ICMP replies).
TCP 8080 refused; targeted scan of 80,443,502,1883,5000,8000,8080,8081,8899,10000
reported all closed. Extended slow TCP scan found no open ports before operator
decided to stop after about one hour; not a complete scan. Initial mDNS discovery
found nothing, repeater initially disabled; post-repeater discovery unconfirmed.
Router capture showed scan probes and replies on IoT interface, plus a separate
bidirectional connection to a public endpoint on TCP 8091, with larger data
packets. Packet list lacks payload and TCP flags. This does not identify the
application protocol or prove LAN API incompatibility. Do not continue broad
port scanning or change firmware, routing or device cloud endpoints on this
evidence. Local TCP backend deferred until supported model/firmware or actual
local service is confirmed. Existing gateway deployment unchanged.

## Official developer access

https://www.ai-ec.cloud/document/api?language=en
https://www.ai-ec.cloud/document/appMQTT?language=en

Vendor DMS documentation specifies MQTT forwarding with QoS 1, default port
8091, platform-assigned SUB/ topics and issued mqttId/keyId/keySecret.
The observed destination port is consistent with this but not proof that the
logger speaks the same protocol or uses the third-party DMS service.
Cloud API requires issued companyCode/key; both interfaces require official
credential issuance, and DMS requires account/device binding. Mobile app
credentials are not established as interchangeable. Request compatibility for
deviceType 55/SP100-12000-48 and logger firmware 2.0.6.1.9, access conditions
and rate limits via official support; no third-party live access tested.
Proceed with existing cloud history investigation independently.
