#!/usr/bin/env bash
# =====================================================================
#  Analisi della parte Docker del server (reverse proxy, reti, volumi)
#  SOLO LETTURA: non avvia, ferma o modifica nulla.
#  Le variabili d'ambiente e le righe con password/segreti vengono MASCHERATE.
#
#  Uso:   sudo bash analisi_docker.sh
#  Report anche in ~/analisi_docker_AAAAMMGG_HHMM.txt
# =====================================================================

UTENTE_REALE=${SUDO_USER:-$USER}
HOME_REALE=$(getent passwd "$UTENTE_REALE" | cut -d: -f6)
REPORT="${HOME_REALE:-/tmp}/analisi_docker_$(date +%Y%m%d_%H%M).txt"
exec > >(tee "$REPORT") 2>&1

sez() { printf '\n==================== %s ====================\n' "$*"; }
# nasconde i valori di password, segreti, token, chiavi
maschera() { sed -E -e 's/((pass(word)?|pwd|secret|token|key|api[_-]?key|credential|auth|users)[A-Za-z0-9_]*["'"'"']?[[:space:]]*[:=][[:space:]]*)[^[:space:],}]+/\1*****/Ig' \
                      -e 's/\$(2[aby]|apr1|argon2[a-z]*|[156])\$[^[:space:]"'"'"',]+/*****/g'; }
rientra() { sed 's/^/  /'; }

[[ $EUID -eq 0 ]] || echo "ATTENZIONE: lanciato senza sudo."
command -v docker >/dev/null || { echo "Docker non installato"; exit 0; }
echo "Analisi Docker - $(date '+%d/%m/%Y %H:%M')"

# ---------------------------------------------------------------------
sez "DOCKER"
docker version --format 'Client {{.Client.Version}} / Server {{.Server.Version}}' 2>&1 | rientra
docker compose version 2>&1 | rientra
docker info --format 'Root dir: {{.DockerRootDir}}
Storage driver: {{.Driver}}
Log driver: {{.LoggingDriver}}
Container: {{.Containers}} ({{.ContainersRunning}} attivi)
Immagini: {{.Images}}' 2>&1 | rientra
echo "daemon.json:"; (cat /etc/docker/daemon.json 2>/dev/null || echo "(assente)") | maschera | rientra
echo "Spazio usato da Docker:"; docker system df 2>&1 | rientra

# ---------------------------------------------------------------------
sez "CONTAINER"
docker ps -a --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}' 2>&1 | rientra
echo
echo "Progetti docker compose:"
docker compose ls -a 2>&1 | rientra

# ---------------------------------------------------------------------
sez "DETTAGLIO CONTAINER (variabili mascherate)"
for C in $(docker ps -a --format '{{.Names}}'); do
  echo "--- $C"
  docker inspect "$C" --format '  immagine:   {{.Config.Image}}
  stato:      {{.State.Status}} (restart: {{.HostConfig.RestartPolicy.Name}})
  comando:    {{json .Config.Cmd}}
  progetto:   {{index .Config.Labels "com.docker.compose.project"}}  file: {{index .Config.Labels "com.docker.compose.project.config_files"}}
  workdir:    {{index .Config.Labels "com.docker.compose.project.working_dir"}}
  reti:       {{range $n, $v := .NetworkSettings.Networks}}{{$n}}={{$v.IPAddress}} {{end}}
  porte:      {{range $p, $b := .NetworkSettings.Ports}}{{$p}}->{{range $b}}{{.HostIp}}:{{.HostPort}} {{end}} {{end}}' 2>&1
  echo "  mount:"
  docker inspect "$C" --format '{{range .Mounts}}    {{.Type}} {{.Source}} -> {{.Destination}} {{if .RW}}rw{{else}}ro{{end}}
{{end}}' 2>&1
  echo "  variabili (solo nomi):"
  docker inspect "$C" --format '{{range .Config.Env}}{{println .}}{{end}}' 2>/dev/null | cut -d= -f1 | grep -v '^$' | tr '\n' ' ' | fold -w 110 | sed 's/^/    /'; echo
  echo "  label di routing (traefik/caddy/virtual_host):"
  docker inspect "$C" --format '{{range $k, $v := .Config.Labels}}{{$k}}={{$v}}
{{end}}' 2>/dev/null | grep -i -E 'traefik|caddy|virtual_host|letsencrypt' | maschera | sed 's/^/    /'
done

# ---------------------------------------------------------------------
sez "RETI"
docker network ls 2>&1 | rientra
for N in $(docker network ls --format '{{.Name}}' | grep -v -E '^(host|none)$'); do
  docker network inspect "$N" --format '  {{.Name}}: driver={{.Driver}} subnet={{range .IPAM.Config}}{{.Subnet}}{{end}} interna={{.Internal}} container={{range .Containers}}{{.Name}} {{end}}' 2>&1
done

# ---------------------------------------------------------------------
sez "VOLUMI E /data"
docker volume ls 2>&1 | rientra
echo "Contenuto di /data:"
ls -la /data 2>&1 | rientra
du -sh /data/* 2>/dev/null | rientra

# ---------------------------------------------------------------------
sez "FILE COMPOSE (segreti mascherati)"
FILES=$(docker ps -a --format '{{.Label "com.docker.compose.project.config_files"}}' 2>/dev/null | tr ',' '\n' | sort -u | grep -v '^$')
for F in $FILES; do
  echo "--- $F"
  [[ -f "$F" ]] && maschera < "$F" | rientra || echo "  (non leggibile)"
  D=$(dirname "$F")
  [[ -f "$D/.env" ]] && { echo "  .env presente in $D (nomi variabili):"; grep -v '^#' "$D/.env" | cut -d= -f1 | grep -v '^$' | tr '\n' ' ' | sed 's/^/    /'; echo; }
done

# ---------------------------------------------------------------------
sez "CONFIGURAZIONE DEL REVERSE PROXY (porte 80/443)"
PROXY=$(docker ps --format '{{.Names}} {{.Ports}}' | grep -E '0\.0\.0\.0:443->' | awk '{print $1}' | head -1)
if [[ -n "$PROXY" ]]; then
  echo "Container che pubblica 80/443: $PROXY ($(docker inspect "$PROXY" --format '{{.Config.Image}}'))"
  for SRC in $(docker inspect "$PROXY" --format '{{range .Mounts}}{{.Source}} {{end}}'); do
    if [[ -f "$SRC" ]]; then
      case "$SRC" in
        *.pem|*.key|*.crt|*acme*.json|*.sqlite|*.db) echo "--- $SRC (certificato/dati: non mostrato)";;
        *) echo "--- $SRC"; head -200 "$SRC" | maschera | rientra;;
      esac
    elif [[ -d "$SRC" ]]; then
      echo "--- cartella $SRC"
      find "$SRC" -maxdepth 3 -type f \( -iname '*caddy*' -o -iname '*.conf' -o -iname '*.toml' -o -iname '*.yml' -o -iname '*.yaml' \) 2>/dev/null | head -20 | while read -r FF; do
        echo "    >> $FF"; head -150 "$FF" | maschera | sed 's/^/       /'
      done
    fi
  done
else
  echo "Nessun container pubblica la 443"
fi

# ---------------------------------------------------------------------
sez "CERTIFICATI CA DEL SERVER"
ls -la /usr/local/share/ca-certificates/ 2>&1 | rientra
grep -l -r "Nobili" /usr/local/share/ca-certificates/ 2>/dev/null | rientra
echo -n "  Nobili Issuing CA nel bundle di sistema: "
awk -v cmd='openssl x509 -noout -subject' '/BEGIN/{c=""} {c=c $0 "\n"} /END/{print c | cmd; close(cmd)}' /etc/ssl/certs/ca-certificates.crt 2>/dev/null | grep -c -i nobili

sez "FINE"
echo "Report salvato in: $REPORT"
[[ -n "$SUDO_USER" ]] && chown "$SUDO_USER" "$REPORT" 2>/dev/null
