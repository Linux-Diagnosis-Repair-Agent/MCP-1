# SysAdmin Copilot website

A responsive, dependency-free website based on the supplied MCP-1 SRS and SDD.
Dashboard, incident workspace, recovery reports, policy architecture, and JSON export are implemented. All diagnostic activity is explicitly simulated. There is no Python orchestrator, MCP server, local LLM, actual fault injection, authentication, persistent server audit storage, or real repair in this delivery. Reports live only in browser memory until exported; refresh clears them.

## Debian LXC deployment on Proxmox

This website is served by Nginx directly inside an unprivileged Debian LXC. Docker is optional and not used in this setup. Suggested website-only resources: 1 CPU core, 512 MB RAM, 512 MB swap and 8 GB disk. This does not size the future model runtime or repair environment.

Create a Debian standard container with a LAN bridge and DHCP. Start it and run these commands in the container console as root:

```bash
apt update
apt install -y nginx unzip curl
systemctl enable --now nginx
```

Copy this project's `web/` contents into `/var/www/sysadmin-copilot/` inside the container. One transfer option is to ZIP the project on your computer, use SCP to copy it to the Proxmox host, and use `pct push CT_ID HOST_ZIP_PATH /root/website.zip` in the Proxmox node shell. Replace the placeholders with actual values. Extract the ZIP inside the container and locate its `web/` folder. Do not use Proxmox's ISO uploader for ZIP files.

Inside the container, from this project's directory:

```bash
install -d -m 755 /var/www/sysadmin-copilot
cp -r web/. /var/www/sysadmin-copilot/
find /var/www/sysadmin-copilot -type d -exec chmod 755 {} +
find /var/www/sysadmin-copilot -type f -exec chmod 644 {} +
cp nginx-lxc.conf /etc/nginx/sites-available/sysadmin-copilot
ln -sfn /etc/nginx/sites-available/sysadmin-copilot /etc/nginx/sites-enabled/sysadmin-copilot
if [ -L /etc/nginx/sites-enabled/default ]; then
    unlink /etc/nginx/sites-enabled/default
fi
nginx -t && systemctl reload nginx
hostname -I
```

Open `http://CONTAINER_IP` from the LAN. This configuration assumes a dedicated container with no other default website. Keep initial deployment on LAN/VPN. Real operator authentication and HTTPS must be designed before exposing actual repair controls beyond that environment.

### Verification and updates

Test all four demo fault scenarios. Expected terminal results are recovered, blocked, inconclusive and not recovered. Export JSON and confirm it is marked as simulated. `/api/` deliberately returns HTTP 503 because no backend is connected.

For updates, copy the changed web files into the same directory and refresh the browser. Nginx configuration changes require `nginx -t && systemctl reload nginx`. Reports remain in browser memory until exported. Back up exported reports and the project source.

### Optional Docker deployment

`compose.yaml`, `nginx.conf` and `.env.example` remain available for a separate Docker-capable guest. They are not required for the Debian LXC deployment. The Compose service defaults to loopback port 8080 and does not mount the Docker socket.

## Backend handoff

See API-CONTRACT.md. Real operations should be introduced only after the backend's target, policy, audit, budgets, timeout, and verification enforcement is implemented and tested. The frontend never substitutes for these controls.

## Validation performed for this delivery

JavaScript syntax check and a headless DOM-stub behavioral check of the four simulated terminal outcomes and call/repair bounds. No rendered browser visual check or Docker execution was performed in the authoring environment. The user confirmed the dashboard loads on their Debian LXC after deploying with Nginx.
