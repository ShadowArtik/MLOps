#!/usr/bin/env bash
# Встановлення Kubeflow 1.11.0 у локальний кластер kind.
#
#   ./scripts/install-kubeflow.sh            створити кластер (якщо його немає) і встановити Kubeflow
#   ./scripts/install-kubeflow.sh --delete   видалити кластер kind разом з Kubeflow
#
# Запускати з Git Bash. Скрипт можна запускати з будь-якої папки.
set -euo pipefail

CLUSTER_NAME="kubeflow"
KF_VERSION="v1.11.0"
# Маніфести Kubeflow 1.11.0 вимагають саме kustomize 5.7.1: у 5.8.x змінилась обробка
# replacements, і профіль користувача створюється з ім'ям "$(profile-name)" замість справжнього.
KUSTOMIZE_VERSION="v5.7.1"

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MANIFESTS_DIR="$PROJECT_DIR/.cache/kubeflow-manifests"
BIN_DIR="$PROJECT_DIR/.cache/bin"
KIND_CONFIG="$PROJECT_DIR/cluster/kind-config.yaml"

# Простори імен, у яких Kubeflow запускає свої поди (чекаємо, поки всі стануть Ready).
NAMESPACES=(cert-manager istio-system auth oauth2-proxy knative-serving kubeflow)

info() { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
fail() { printf '\033[1;31mПомилка:\033[0m %s\n' "$*" >&2; exit 1; }

require_tools() {
    for tool in docker kind kubectl git curl; do
        command -v "$tool" >/dev/null 2>&1 || fail "не знайдено '$tool'. Встановіть його і відкрийте новий термінал."
    done
    docker info >/dev/null 2>&1 || fail "Docker Engine не запущений. Запустіть Docker Desktop."
}

# Завантажує потрібну версію kustomize у .cache/bin (системна версія може бути несумісною).
get_kustomize() {
    local base="https://github.com/kubernetes-sigs/kustomize/releases/download/kustomize%2F$KUSTOMIZE_VERSION"
    if [[ "$OSTYPE" == msys* || "$OSTYPE" == cygwin* ]]; then   # Git Bash / MSYS2 на Windows
        KUSTOMIZE="$BIN_DIR/kustomize.exe"
        if [[ ! -x "$KUSTOMIZE" ]]; then
            info "Завантаження kustomize $KUSTOMIZE_VERSION"
            mkdir -p "$BIN_DIR"
            curl -fsSL -o "$BIN_DIR/kustomize.zip" "$base/kustomize_${KUSTOMIZE_VERSION}_windows_amd64.zip"
            if command -v unzip >/dev/null 2>&1; then
                unzip -oq "$BIN_DIR/kustomize.zip" -d "$BIN_DIR"
            else
                powershell.exe -NoProfile -Command "Expand-Archive -Force '$(cygpath -w "$BIN_DIR/kustomize.zip")' '$(cygpath -w "$BIN_DIR")'"
            fi
            rm "$BIN_DIR/kustomize.zip"
        fi
    else
        KUSTOMIZE="$BIN_DIR/kustomize"
        if [[ ! -x "$KUSTOMIZE" ]]; then
            info "Завантаження kustomize $KUSTOMIZE_VERSION"
            mkdir -p "$BIN_DIR"
            curl -fsSL "$base/kustomize_${KUSTOMIZE_VERSION}_linux_amd64.tar.gz" | tar -xz -C "$BIN_DIR"
        fi
    fi
    info "kustomize: $("$KUSTOMIZE" version)"
}

create_cluster() {
    if kind get clusters | grep -qx "$CLUSTER_NAME"; then
        info "Кластер '$CLUSTER_NAME' вже існує"
    else
        info "Підняття ліміту inotify у віртуальній машині Docker"
        docker run --rm --privileged alpine sysctl -w fs.inotify.max_user_watches=1255360
        info "Створення кластера kind '$CLUSTER_NAME'"
        kind create cluster --name "$CLUSTER_NAME" --config "$KIND_CONFIG"
    fi
    kubectl config use-context "kind-$CLUSTER_NAME" >/dev/null
}

download_manifests() {
    if [[ -d "$MANIFESTS_DIR/.git" ]]; then
        info "Маніфести Kubeflow $KF_VERSION вже завантажені: $MANIFESTS_DIR"
        return
    fi
    info "Завантаження маніфестів Kubeflow $KF_VERSION"
    # autocrlf=false: на Windows git інакше замінить кінці рядків на CRLF,
    # і в значення з файлів params.env потрапить зайвий символ \r.
    git -c core.autocrlf=false -c core.longpaths=true clone --depth 1 --branch "$KF_VERSION" \
        https://github.com/kubeflow/manifests.git "$MANIFESTS_DIR"
}

install_kubeflow() {
    info "Встановлення Kubeflow (повтор кожні 20 с, поки всі ресурси не застосуються)"
    cd "$MANIFESTS_DIR"
    # Перші спроби зазвичай частково невдалі: ресурси, що спираються на CRD або вебхуки
    # (cert-manager, Istio), не можна створити, поки ті не запрацюють. Тому застосовуємо в циклі.
    local attempt=1
    while ! "$KUSTOMIZE" build example | kubectl apply --server-side --force-conflicts -f - >/dev/null; do
        info "Спроба $attempt не вдалася повністю — повтор через 20 с"
        attempt=$((attempt + 1))
        sleep 20
    done
    info "Усі ресурси застосовано (спроб: $attempt)"
}

wait_for_pods() {
    info "Очікування готовності подів (образи ще завантажуються, це може тривати до години)"
    for ns in "${NAMESPACES[@]}"; do
        local attempt
        for attempt in $(seq 1 60); do
            # Поди завершених Job (phase=Succeeded) ніколи не стають Ready, тому їх пропускаємо.
            if kubectl wait pods --all -n "$ns" --for=condition=Ready \
                --field-selector=status.phase!=Succeeded --timeout=60s >/dev/null 2>&1; then
                info "$ns: усі поди готові"
                continue 2
            fi
            info "$ns: поди ще не готові (перевірка $attempt/60)"
        done
        kubectl get pods -n "$ns"
        fail "поди в $ns не стали готовими. Подробиці: kubectl describe pods -n $ns"
    done
}

print_next_steps() {
    info "Kubeflow встановлено. Стан подів:"
    kubectl get pods -A
    cat <<'EOF'

Відкрити веб-інтерфейс Kubeflow:
    kubectl port-forward svc/istio-ingressgateway -n istio-system 8080:80
    браузер: http://localhost:8080   логін: user@example.com   пароль: 12341234
EOF
}

case "${1:-}" in
    --delete)
        require_tools
        info "Видалення кластера '$CLUSTER_NAME'"
        kind delete cluster --name "$CLUSTER_NAME"
        ;;
    "")
        require_tools
        get_kustomize
        create_cluster
        download_manifests
        install_kubeflow
        wait_for_pods
        print_next_steps
        ;;
    *)
        sed -n '2,7p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
        exit 1
        ;;
esac
