# AWS free plan, baby steps

Audience: account owner only. Every step is a console action unless marked PowerShell.
Goal: one EC2 instance with a fixed public IP, ports 22/80/443 only, budget alarm active.
Requirement: AQ-01 (instance and region), AQ-08 (credit and expiry). See `docs/spec/deployment.md`.

Stop after step 8 and hand the IP back. Deployment, TLS, ingestion and evidence are done by the
operator, not by you.

## Step 0: pick two values first

| Decision | Suggested | Why |
|---|---|---|
| Region | `ap-south-1` (Mumbai) | lowest latency from Pakistan, same region for every resource |
| Monthly cap | 5 USD | free plan credit is finite, this is the guard rail |

Write the region down. Every AWS screen must show the same region in the top right.

## Step 1: budget alarm first, before any resource

1. Sign in to the AWS console.
2. Top right, click your account name, then `Billing and Cost Management`.
3. Left menu, `Budgets`, then `Create budget`.
4. Choose `Monthly cost budget`, name it `bankrag-guard`.
5. Budgeted amount: `5` USD.
6. Alert threshold: `80` percent, email: your address.
7. Create.

Budgets are free for the first two. If the console refuses on the free plan, use `Billing`,
`Alarms`, `Create alarm` with the same 5 USD threshold.

## Step 2: create the SSH key pair

1. Search `EC2` in the top search bar, open the EC2 console.
2. Left menu, `Network and Security`, `Key Pairs`.
3. `Create key pair`. Name `bankrag-key`. Type `RSA`. Format `.pem`.
4. Create. The file downloads once. Move it to `C:\Users\mhass\.ssh\bankrag-key.pem`.
5. Lock the file down in PowerShell:

```powershell
icacls "C:\Users\mhass\.ssh\bankrag-key.pem" /inheritance:r
icacls "C:\Users\mhass\.ssh\bankrag-key.pem" /grant:r "$($env:USERNAME):(R)"
```

Without this, SSH on Windows refuses the key as too open. Never paste the file contents anywhere.

## Step 3: create the security group

1. EC2 left menu, `Security Groups`, `Create security group`.
2. Name `bankrag-sg`, description `bankrag public edge`.
3. VPC: the default one.
4. Inbound rules, exactly three:

| Type | Port | Source |
|---|---|---|
| SSH | 22 | My IP |
| HTTP | 80 | Anywhere, 0.0.0.0/0 |
| HTTPS | 443 | Anywhere, 0.0.0.0/0 |

5. Outbound: leave default, all traffic.
6. Create.

Do not add 3000, 6333, 9090, 15672 or any service port. Grafana is reached later through an SSH
tunnel. The app already binds internal services to 127.0.0.1.

## Step 4: launch the instance

1. EC2 left menu, `Instances`, `Launch instances`.
2. Name `bankrag-ops`.
3. AMI: `Ubuntu Server 24.04 LTS (HVM), SSD Volume Type`, x86_64.
4. Instance type: try `m7i-flex.large` (2 vCPU, 8 GiB).
5. If it is greyed out, the free plan is limiting types. Pick the largest type the wizard marks
   eligible. Below 4 GiB stop and message me before launching, the stack will not fit.
6. Key pair: `bankrag-key`.
7. Network: default VPC, default subnet, `Auto-assign public IP` enabled.
8. Firewall: `Select existing security group`, choose `bankrag-sg`.
9. Storage: `30` GiB, `gp3`.
10. Advanced details: leave IAM instance profile empty. The app needs no AWS API access.
11. Launch. Wait until instance state is `Running` and status checks are `2/2`.

## Step 4b: if a micro instance already exists

A default free-plan `t3.micro` has 908 MiB RAM and a 6.7 GB root disk. The stack needs 8 GiB and
30 GB. Resize before installing anything.

1. EC2, `Instances`, select `bankrag-ops`, `Instance state`, `Stop instance`. Wait for `Stopped`.
2. `Actions`, `Instance settings`, `Change instance type`. Pick `t3.large` (2 vCPU, 8 GiB) first,
   it is the same family and always offered. `m7i-flex.large` is acceptable if listed.
3. If the type is greyed out, the free plan is enforcing its limits. Upgrade the account to the paid
   plan from `Billing and Cost Management`; the signup credits still apply. Tell me before paying
   anything beyond the 5 USD budget.
4. EC2, `Volumes`, select the root volume, `Actions`, `Modify volume`, size `30` GiB, type `gp3`.
5. `Instance state`, `Start instance`. The Elastic IP stays attached across stop and start.
6. Grow the filesystem, then verify:

```bash
sudo growpart /dev/nvme0n1 1
sudo resize2fs /dev/nvme0n1p1
df -h /
free -h
```

Expect about 30 GB total and 8 GiB RAM. If `growpart` reports no change, run `lsblk` and send me
the output.

7. Optional but recommended before a Docker build on 8 GiB:

```bash
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

## Step 5: attach a fixed IP

1. EC2 left menu, `Elastic IPs`, `Allocate Elastic IP address`, allocate.
2. Select the new address, `Actions`, `Associate Elastic IP address`.
3. Resource type `Instance`, choose `bankrag-ops`, associate.
4. Copy the Elastic IP. This is the address for DNS, TLS and all later steps.

An Elastic IP is free while attached. Release it when the demo is over, not before.

## Step 6: first SSH login

From PowerShell:

```powershell
ssh -i C:\Users\mhass\.ssh\bankrag-key.pem ubuntu@<ELASTIC_IP>
```

Type `yes` at the fingerprint prompt. If it says `Permission denied (publickey)`, the user is not
`ubuntu` or the key permissions from step 2 were not applied.

## Step 7: install Docker and open the firewall

Paste these inside the SSH session, one block:

```bash
sudo apt-get update
sudo apt-get install -y docker.io docker-compose-v2 git ufw
sudo usermod -aG docker ubuntu
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw --force enable
```

Then close the session and reconnect, so the docker group applies:

```powershell
exit
ssh -i C:\Users\mhass\.ssh\bankrag-key.pem ubuntu@<ELASTIC_IP>
```

Check:

```bash
docker --version
docker compose version
```

Both must print a version. If `docker compose` is missing, run
`sudo apt-get install -y docker-compose-v2` again and reconnect.

## Step 8: hand back

Send me only these four facts:

1. Elastic IP.
2. Region.
3. Instance type that launched.
4. Confirmation the key is at `C:\Users\mhass\.ssh\bankrag-key.pem`.

I then do clone, production `.env`, `docker compose up --build -d`, ingestion, smoke check, TLS,
Grafana access and Vercel wiring. Do not paste the `.pem` contents or any secret in chat.

## If you want to continue alone

```bash
git clone https://github.com/m-hassanqureshi/bankrag-ops /opt/bankrag-ops
cd /opt/bankrag-ops
git checkout main
cp .env.example .env
nano .env
```

Fill `GATEWAY_API_KEY`, `GRAFANA_ADMIN_PASSWORD`, `GROQ_API_KEY`, `GROQ_MODEL`, and leave
`LLM_BASE_URL` empty. Then:

```bash
docker compose up --build -d
docker compose ps
python3 scripts/download_dataset.py
python3 scripts/ingest_manifest.py --api-key "$GATEWAY_API_KEY"
python3 scripts/smoke_check.py --api-key "$GATEWAY_API_KEY"
```

TLS needs a hostname. With no domain, use `<ELASTIC_IP>.nip.io`, then:

```bash
sudo apt-get install -y certbot
sudo certbot certonly --standalone -d <ELASTIC_IP>.nip.io
```

The 443 nginx server block is still an open item, tracked as AQ-03. Send me the hostname and I will
commit it rather than editing the host by hand.

## Cost and safety notes

| Risk | Action |
|---|---|
| Instance left running | stop it when not demoing, start before the demo |
| Elastic IP forgotten | release it after the demo |
| Free plan credit expiry | check `Billing`, `Credits` before the demo, AQ-08 |
| Port 3000 exposed | do not add it, use `ssh -L 3000:127.0.0.1:3000 ubuntu@<IP>` |
| Secret in git | only edit `.env` on the host, never `.env.example` |
