#!/usr/bin/env bash
# Встановлення ArgoCD у локальний кластер kind (той самий, де працює Kubeflow).
#
#   ./scripts/install-argocd.sh --run       встановити ArgoCD і показати пароль адміністратора
#   ./scripts/install-argocd.sh --password  показати пароль адміністратора ще раз
#   ./scripts/install-argocd.sh --delete    видалити ArgoCD з кластера
#
# Запускати з Git Bash. Скрипт можна запускати з будь-якої папки.
set -euo pipefail

ARGOCD_VERSION="v3.6.4"
NAMESPACE="argocd"
INSTALL_URL="https://raw.githubusercontent.com/argoproj/argo-cd/${ARGOCD_VERSION}/manifests/install.yaml"

info() { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
fail() { printf '\033[1;31mПомилка:\033[0m %s\n' "$*" >&2; exit 1; }

usage() {
    sed -n '2,8p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
    exit "${1:-0}"
}

require_cluster() {
    command -v kubectl >/dev/null 2>&1 || fail "не знайдено kubectl"
    kubectl cluster-info >/dev/null 2>&1 || fail "кластер недоступний. Запустіть Docker Desktop і перевірте: kubectl get nodes"
}

show_password() {
    # Пароль генерується під час першого запуску ArgoCD і зберігається в Secret (у base64).
    local password
    password="$(kubectl -n "$NAMESPACE" get secret argocd-initial-admin-secret \
        -o jsonpath='{.data.password}' | base64 -d)"
    info "Логін: admin   Пароль: $password"
}

cmd_run() {
    info "Створення простору імен $NAMESPACE"
    kubectl create namespace "$NAMESPACE" --dry-run=client -o yaml | kubectl apply -f -

    info "Встановлення ArgoCD $ARGOCD_VERSION"
    # --server-side: CRD ArgoCD завеликі для звичайного kubectl apply (ліміт анотації 256 КБ).
    kubectl apply -n "$NAMESPACE" --server-side --force-conflicts -f "$INSTALL_URL"

    info "Очікування готовності компонентів ArgoCD (до 10 хв)"
    kubectl wait -n "$NAMESPACE" --for=condition=Available deployment --all --timeout=10m
    kubectl rollout status -n "$NAMESPACE" statefulset/argocd-application-controller --timeout=10m

    kubectl get pods -n "$NAMESPACE"
    show_password
    cat <<'EOF'

Відкрити веб-інтерфейс ArgoCD:
    kubectl port-forward svc/argocd-server -n argocd 8443:443
    браузер: https://localhost:8443  (самопідписаний сертифікат: "Додатково" -> "Перейти на сайт")
EOF
}

cmd_delete() {
    info "Видалення ArgoCD"
    kubectl delete -n "$NAMESPACE" -f "$INSTALL_URL" --ignore-not-found
    kubectl delete namespace "$NAMESPACE" --ignore-not-found
}

[[ $# -ge 1 ]] || usage 1
case "$1" in
    -h|--help)   usage ;;
    -r|--run)    require_cluster; cmd_run ;;
    -p|--password) require_cluster; show_password ;;
    -d|--delete) require_cluster; cmd_delete ;;
    *) echo "Невідома команда: $1" >&2; usage 1 ;;
esac
