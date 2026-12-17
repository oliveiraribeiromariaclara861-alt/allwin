#!/bin/bash
# ALL WIN STUDIO: instalação automática na Oracle Cloud (Always Free, Ubuntu 24.04).
# Cole este texto inteiro no campo "Cloud-init script" ao criar a instância.
# Troque só a senha da linha abaixo. Use apenas letras e números, sem espaços.
ACCESS_CODE="TROQUEPELASUASENHA"

set -eux
exec > /var/log/allwin-instalacao.log 2>&1
export DEBIAN_FRONTEND=noninteractive

# A imagem Ubuntu da Oracle bloqueia tudo menos SSH. Liberamos o site (80 e 443).
iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT
iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT
netfilter-persistent save || true

apt-get update
apt-get install -y docker.io docker-compose-v2 git openssl curl
systemctl enable --now docker

git clone https://github.com/oliveiraribeiromariaclara861-alt/allwin.git /opt/allwin
cd /opt/allwin/studio

# Endereço com HTTPS sem precisar comprar domínio: 1-2-3-4.sslip.io aponta para o IP 1.2.3.4
IP=$(curl -fsS https://api.ipify.org)
DOMAIN="$(echo "$IP" | tr . -).sslip.io"
cat > .env <<ENV
ACCESS_CODE=${ACCESS_CODE}
SECRET_KEY=$(openssl rand -hex 32)
STUDIO_DOMAIN=${DOMAIN}
RETENTION_DAYS=10
ENV
chmod 600 .env

docker compose up -d --build
echo "https://${DOMAIN}" > /opt/allwin/ENDERECO.txt

# Atualização automática: a cada 30 minutos confere se o estúdio mudou no GitHub.
cat > /usr/local/bin/allwin-atualizar <<'UPD'
#!/bin/bash
cd /opt/allwin || exit 0
git fetch -q origin main || exit 0
if ! git diff --quiet HEAD origin/main -- studio; then
  git merge -q --ff-only origin/main && cd studio && docker compose up -d --build
fi
UPD
chmod +x /usr/local/bin/allwin-atualizar
echo "*/30 * * * * root /usr/local/bin/allwin-atualizar >> /var/log/allwin-atualizacao.log 2>&1" > /etc/cron.d/allwin
echo "ALL WIN STUDIO instalado em https://${DOMAIN}"
