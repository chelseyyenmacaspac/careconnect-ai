# WiFi and Network Troubleshooting
Sunrise Health Network (fictional). Comprehensive IT User Support Guide, hospital version of the class sample guide. Synthetic content for a class project.

## 1. Introduction
This guide helps hospital staff, patients, and visitors fix common WiFi and network problems at Sunrise Health Network (about 1,000 employees across the main hospital and Northside Clinic). It covers connection steps, how the hospital network is set up, and when to contact IT. Patient care comes first: if a network problem stops charting or medication scanning for a whole unit, treat it as an outage and call IT right away (section 9).

## 2. Understanding your network environment
- SunriseStaff: secure WiFi for staff and hospital-owned devices (workstations on wheels, Epic Rover phones, barcode scanners). Sign in with your network username and password.
- SunriseGuest: WiFi for patients and visitors. No password; accept the terms page that opens in the browser.
- SunriseDevices: a separate network for medical devices (IV pumps, monitors). Staff never join this network with personal devices.
- Wired Ethernet: nurse station workstations, label and wristband printers, and docking stations.
- SunriseConnect VPN: remote access for on-call doctors and remote staff.
- Access points in every hallway, with seamless roaming between floors.
Always use SunriseStaff on staff devices to reach Epic and other internal systems.

## 3. Basic troubleshooting checklist
Before contacting IT, check these:
1. WiFi is turned on and airplane mode is off.
2. You are connected to SunriseStaff (staff) or SunriseGuest (patients and visitors).
3. Restart the device.
4. Move closer to a hallway access point.
5. Ask a coworker nearby whether they have the same problem.

## 4.1 Can't connect to WiFi
1. Make sure the correct network is selected: SunriseStaff for staff, SunriseGuest for patients and visitors.
2. Re-enter your network username and password.
3. Forget the network and reconnect: open WiFi settings, choose the network, select Forget, then connect again.
4. Check whether people nearby can connect. If nobody on the unit can, it is an outage: report it.

## 4.2 Connected to WiFi but no internet or no Epic
1. Toggle WiFi off and on, and try several websites.
2. Disconnect from the VPN, if connected, and test again.
3. Restart the device.
4. If the internet works but Epic will not load, it may be an Epic problem, not WiFi. See the EHR login and downtime guide.
5. Report it if several people nearby have the same problem.

## 4.3 Slow connection or dropped signal
1. Move closer to a hallway access point and away from crowded rooms such as conference rooms during huddles.
2. Pause large downloads, video streaming, and cloud sync (OneDrive).
3. Use an Ethernet cable at a workstation if available.
4. Tell IT the room numbers where the signal is weak.

## 4.4 WiFi authentication errors
1. Your password may have expired (every 90 days); reset it, then reconnect.
2. Make sure the device date and time are correct; wrong time breaks sign-in.
3. Restart the device and reconnect.

## 4.5 Guest WiFi for patients and visitors
- Connect to SunriseGuest and accept the terms page. If the page does not appear, open any website.
- Guest WiFi disconnects after 12 hours; reconnect and accept the terms again.
- For video visits from a patient room, sit near the door or window for a stronger signal.

## 5. Busy-unit WiFi tips
Many devices share the same WiFi on a busy unit. To keep it working:
- Do not connect personal devices to SunriseStaff; use SunriseGuest.
- Workstations on wheels lose WiFi in elevators and stairwells; wait 30 seconds after leaving one.
- Use Ethernet at the nurse station for large files and printing.
- Report weak-signal rooms to IT.
- Follow IT announcements on the intranet about planned maintenance and downtime.

## 6. VPN troubleshooting for remote staff
1. Make sure the SunriseConnect VPN app is up to date.
2. Restart your home modem or router.
3. Connect with an Ethernet cable for a steadier connection.
4. Try the alternate VPN gateway (SunriseConnect West).
5. Contact IT if the VPN drops often. MFA problems are covered in the VPN, MFA, and remote work guide.

## 7. Wired network troubleshooting
- Make sure the Ethernet cable is pushed in fully at both ends.
- Restart the workstation or docking station.
- Try another cable or another wall port.
- Check that the network adapter is enabled.
- Printers on Ethernet: if one printer is offline but others work, see the printers and labels guide.

## 8. Advanced troubleshooting (for IT staff and power users)
- Flush the DNS cache. Windows: ipconfig /flushdns. Mac: sudo killall -HUP mDNSResponder.
- Run a network diagnostic. Windows: Network Troubleshooter. Mac: Wireless Diagnostics.
- Run a speed test to check bandwidth.
- Never change settings on medical devices or the SunriseDevices network.

## 9. When to contact IT support
Contact IT if:
- WiFi or internet is down for your whole unit or area (this is an outage: call the urgent line).
- Epic, medication scanning, or patient monitoring is affected by the network.
- You cannot sign in to SunriseStaff.
- Your connection drops many times a day.
- You cannot reach internal systems.
- The VPN keeps failing.

## 10. IT support contact information
Sunrise IT Help Desk (fictional contact details for this class project):
- Phone: (555) 010-4357, or extension 4357 (HELP) from any hospital phone
- Urgent outage line, 24/7: (555) 010-9111
- Email: itsupport@sunrisehealth.example
- Ticket portal: help.sunrisehealth.example, or ask CareConnect AI to open a ticket
- Hours: help desk 7:00 AM to 7:00 PM every day; on-call technician after hours

## 11. Best practices for network reliability
- Restart your device at the start of each shift.
- Do not install unapproved software.
- Keep your device's operating system up to date.
- Use Ethernet for large meetings and presentations.
- Report problems that keep coming back, with room numbers and times.

## 12. Conclusion
Most WiFi and network problems can be fixed with the steps in this guide. Following them keeps the network stable for patient care, and anything that affects a whole unit should go to IT right away.
