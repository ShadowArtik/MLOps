# MLOps: Expense Category Prediction with Kubeflow, GitHub Actions and ArgoCD

A machine learning model that predicts the category of an expense from its description — `Таксі до вокзалу` →
`TRANSPORT`. The categories come from the Expense Tracker of practical project №1
([Containerization](https://github.com/ShadowArtik/Containerization)): `FOOD`, `TRANSPORT`, `ENTERTAINMENT`,
`HEALTH`, `OTHER`.

Built as practical project №3 «Creating an ML Ops pipeline» (DevOps and Cloud application fundamentals, NURE).

The project has two parts:

1. **Kubeflow pipeline.** Kubeflow 1.11 runs in a local Kubernetes cluster (kind). A five-step pipeline loads the
   data, trains the model, evaluates it and makes predictions.
2. **CI/CD.** The same model is served as a REST API. GitHub Actions tests the code and builds a Docker image,
   and ArgoCD deploys it to the cluster.

## How it works

```
git push to main
   │
   ▼
GitHub Actions ── test:             11 API tests → compile the Kubeflow pipeline
   │              build-and-deploy: Docker image → GHCR → new tag in k8s/kustomization.yaml → bot commit
   ▼
GitHub (commit "Deploy expense-api <sha>")
   │  ArgoCD polls the repository (about every 3 minutes)
   ▼
ArgoCD in the cluster → applies k8s/ → Kubernetes replaces the pods (rolling update)
```

GitHub Actions never touches the cluster. It only changes one line in Git — the image tag `newTag` in
`k8s/kustomization.yaml` — and ArgoCD pulls the change from inside the cluster (GitOps).

## Kubeflow pipeline

`pipeline/expense_pipeline.py` defines the pipeline with the kfp SDK. Every step runs in its own pod; steps pass
data to each other as artifacts.

| Step             | What it does                                                                     |
|------------------|----------------------------------------------------------------------------------|
| `load-data`      | downloads `data/expenses.csv` from GitHub, drops empty rows and duplicates       |
| `split-data`     | stratified train/test split (75 / 25), so every category is in both parts        |
| `train-model`    | trains TF-IDF over character n-grams (2–4) + logistic regression                 |
| `evaluate-model` | computes accuracy, macro F1 and the confusion matrix on the test set              |
| `predict`        | predicts the category and confidence for new descriptions                        |

`predict` runs only if accuracy ≥ `min_accuracy` (0.8 by default) — the `dsl.If` block `accuracy-ok`.

Character n-grams make the model robust to Ukrainian word endings: `кава`, `каву` and `кави` look alike to it.

The dataset is synthetic: `data/generate_dataset.py` builds 700 descriptions from templates with a fixed seed
(453 remain after removing duplicates). That is why accuracy and F1 on the test set are 1.0.

## REST API

`api/app.py` is a FastAPI application. The model is trained during `docker build`, so the image contains both
the code and the model.

| Method | Path                     | Description                                                       |
|--------|--------------------------|-------------------------------------------------------------------|
| GET    | `/health`                | `{"status": "UP"}`, used by the Kubernetes probes                  |
| GET    | `/info`                  | image version (commit SHA), pod name, model classes, threshold    |
| GET    | `/predict?text=Таксі`    | prediction for one description                                    |
| POST   | `/predict`               | prediction for a list: `{"descriptions": ["...", "..."]}`         |
| GET    | `/docs`                  | Swagger UI                                                        |

Each prediction contains `category`, `confidence` and `low_confidence` — `true` when the confidence is below
`CONFIDENCE_THRESHOLD`.

Settings come from environment variables:

| Variable               | Default            | In Kubernetes                            |
|------------------------|--------------------|------------------------------------------|
| `CONFIDENCE_THRESHOLD` | `0.5`              | ConfigMap generated from `k8s/config.env` |
| `APP_VERSION`          | `local`            | build argument, set by CI to the commit SHA |
| `MODEL_PATH`           | `model/model.pkl`  | —                                        |

## Prerequisites

- Docker Desktop (running)
- kind, kubectl, git, curl
- Git Bash on Windows — to run the scripts in `scripts/`
- Python 3.12 — only for running the tests or compiling the pipeline locally

## Run

1. Create the cluster and install Kubeflow (the first run takes up to an hour while images are downloaded):

   ```bash
   ./scripts/install-kubeflow.sh
   ```

2. Open Kubeflow at http://localhost:8080 (login `user@example.com`, password `12341234`):

   ```bash
   kubectl port-forward svc/istio-ingressgateway -n istio-system 8080:80
   ```

3. Run the pipeline. In Kubeflow: **Pipelines → Upload pipeline** → `deploy/expense-pipeline.yaml` →
   **Create run**. Choose an **Experiment** — Kubeflow requires one in multi-user mode.

   Kubeflow caches steps: if the data and parameters have not changed, a new run takes the results from the
   previous one (`This step output is taken from cache`).

4. Install ArgoCD (prints the admin password):

   ```bash
   ./scripts/install-argocd.sh --run
   ```

5. Create the ArgoCD Application. From now on ArgoCD deploys `k8s/` automatically:

   ```bash
   kubectl apply -f argocd/application.yaml
   ```

6. Open the ArgoCD UI at https://localhost:8443 (user `admin`) and the API at http://localhost:8000/info:

   ```bash
   kubectl port-forward svc/argocd-server -n argocd 8443:443
   kubectl port-forward svc/expense-api -n expense-api 8000:80
   ```

## CI/CD

`.github/workflows/ci.yaml` runs on push to `main` when `api/`, `data/`, `pipeline/` or the workflow itself
changes, on pull requests (tests only) and manually.

| Job                | Steps                                                                                   |
|--------------------|-----------------------------------------------------------------------------------------|
| `test`             | pytest (11 tests), compile the pipeline, upload `expense-pipeline.yaml` as an artifact |
| `build-and-deploy` | build the image, push `ghcr.io/shadowartik/expense-api:<sha7>` and `:latest`, write the tag to `k8s/kustomization.yaml`, commit as `github-actions[bot]` |

The bot commit changes only `k8s/`, which is not in `paths`, so it does not trigger the workflow again.

ArgoCD (`argocd/application.yaml`) watches `k8s/` on `main` with automated sync:

- `prune` — resources removed from Git are removed from the cluster;
- `selfHeal` — manual changes in the cluster are reverted to the state in Git.

To make ArgoCD check Git right away instead of waiting for the next poll:

```bash
kubectl annotate application expense-api -n argocd argocd.argoproj.io/refresh=hard --overwrite
```

## Check

| Command                                                      | What it shows                                   |
|--------------------------------------------------------------|-------------------------------------------------|
| `kubectl get pods -A`                                        | all pods in all namespaces                      |
| `kubectl get pods -A --field-selector=status.phase=Running`  | running pods                                    |
| `kubectl get pods -n kubeflow -o 'custom-columns=POD:.metadata.name,CONTAINERS:.status.containerStatuses[?(@.state.running)].name,SIDECARS:.status.initContainerStatuses[?(@.state.running)].name'` | running containers in Kubeflow pods, including Istio sidecars |
| `kubectl get application -n argocd`                          | ArgoCD sync and health status                   |
| `kubectl get all -n expense-api`                             | the API: pods, service, deployment, replica sets |
| `kubectl get rs -n expense-api -o wide`                      | one replica set per deployed image version      |

## Local development

```bash
pip install -r api/requirements.txt pytest httpx kfp==2.15.2
pytest api/tests -v                      # API tests
python pipeline/expense_pipeline.py      # compile the pipeline to deploy/expense-pipeline.yaml

docker build -f api/Dockerfile -t expense-api:local .
docker run --rm -p 8000:8000 expense-api:local   # http://localhost:8000/docs
```

## Clean up

```bash
./scripts/install-argocd.sh --delete
./scripts/install-kubeflow.sh --delete   # deletes the whole kind cluster
```

## Project layout

```
.
├── .github/workflows/ci.yaml    # CI: tests, pipeline compilation, image build, tag update
├── api/
│   ├── app.py                   # REST API (FastAPI)
│   ├── train.py                 # trains the model for the API image
│   ├── Dockerfile               # image with the API and the trained model
│   ├── requirements.txt
│   └── tests/test_api.py        # 11 API tests
├── argocd/application.yaml      # ArgoCD Application: watches k8s/ in this repository
├── cluster/kind-config.yaml     # local kind cluster for Kubeflow 1.11
├── data/
│   ├── expenses.csv             # dataset: description, amount, category
│   └── generate_dataset.py      # generates the dataset
├── deploy/expense-pipeline.yaml # compiled pipeline, uploaded to Kubeflow
├── k8s/                         # Namespace, Deployment, Service, ConfigMap via kustomize
├── pipeline/expense_pipeline.py # Kubeflow pipeline
└── scripts/
    ├── install-kubeflow.sh      # creates the cluster and installs Kubeflow
    └── install-argocd.sh        # installs ArgoCD
```
