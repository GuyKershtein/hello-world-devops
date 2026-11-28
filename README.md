# Hello World – CI/CD & GitOps Pipeline

## Project overview

A Flask app that serves **Hello World**, delivered by a full pipeline:

```
GitHub ──► Jenkins ──► Docker build ──► Tag ──► Trivy scan ──► Docker Hub
   │
   └──► Argo CD (watches repo) ──► Helm chart + environments/<env>/values.yaml ──► Kubernetes
```

| Path | Purpose |
|------|---------|
| `app/` | Flask application (`/` = Hello World, `/healthz` = probe) |
| `Dockerfile` | Container image (python-slim, gunicorn, non-root) |
| `Jenkinsfile` | CI: Clone → Docker Build → Tag → Trivy Scan → Push |
| `k8s/` | Plain manifests (2 replicas, NodePort 30080) |
| `helm/hello-world/` | Helm chart; the app runs as an **Argo Rollouts canary** (`templates/rollout.yaml`) |
| `environments/{dev,stage,prod}/` | Per-environment values (replicas, image tag, nodePort) |
| `argocd/` | Argo CD `Application`s with automated sync |

| Env | Replicas | Image tag | NodePort |
|-----|----------|-----------|----------|
| dev | 1 | `dev-latest` | 30081 |
| stage | 2 | `v1-rc` | 30082 |
| prod | 3 | `v2` | 30083 |

> If you fork this repo, replace `kershteinguy` (Jenkinsfile, k8s/, helm values) and
> `GuyKershtein` (argocd/*.yaml) with your own Docker Hub / GitHub names.

## Prerequisites

Install: **Docker, Jenkins** (VM or container), **k3s** (or kind/minikube), **git**,
**Trivy**, **Helm**, **Argo CD**, and **Argo Rollouts** (optional, for progressive delivery).

```bash
# Jenkins in a container (with access to the host Docker daemon)
docker run -d --name jenkins -p 8080:8080 -p 50000:50000 \
  -v jenkins_home:/var/jenkins_home -v /var/run/docker.sock:/var/run/docker.sock \
  --user root jenkins/jenkins:lts
# Install docker CLI + trivy inside the container (or use a VM agent that has them)

# k3s
curl -sfL https://get.k3s.io | sh -

# Helm
curl https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash

# Argo CD
kubectl create namespace argocd
kubectl apply -n argocd -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml

# Argo Rollouts (optional)
kubectl create namespace argo-rollouts
kubectl apply -n argo-rollouts -f https://github.com/argoproj/argo-rollouts/releases/latest/download/install.yaml
```

## Run locally

```bash
docker build -t <dockerhub-user>/hello-world:v1 .
docker run --rm -p 5000:5000 <dockerhub-user>/hello-world:v1   # http://localhost:5000
docker push <dockerhub-user>/hello-world:v1
```

## Jenkins pipeline

1. Add a Jenkins credential **`dockerhub-creds`** (Username with password; use a Docker Hub access token).
2. New Item → **Pipeline** → *Pipeline script from SCM* → your GitHub repo → script path `Jenkinsfile`.
3. Build Now. Stages: `Clone Repository` → `Docker Build` → `Tag Image` → `Trivy Scan` → `Push to Docker Hub`.

Screenshot of a successful run (add yours):

![Jenkins success](docs/jenkins-success.png)

## Deployment instructions

### 1. Plain manifests
```bash
kubectl apply -f k8s/
kubectl get pods,svc
```

### 2. Helm
```bash
cd helm/hello-world
helm install hello-world .
# per environment:
helm install hello-world-dev . -f ../../environments/dev/values.yaml -n dev --create-namespace
```

### 3. Argo CD (GitOps)
```bash
kubectl apply -f argocd/application-dev.yaml     # also stage / prod
kubectl -n argocd get applications
# UI: kubectl -n argocd port-forward svc/argocd-server 8443:443
# password: kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d
```
Argo CD syncs automatically (`prune` + `selfHeal`). To promote a release, edit
`environments/<env>/values.yaml` (image tag / replicas), commit, push — Argo CD does the rest.

### 4. Canary releases (Argo Rollouts)
The Helm chart deploys a `Rollout` (not a `Deployment`). A new image tag is released in steps
defined in `values.yaml` under `canary.steps` (25% -> pause 20s -> 50% -> pause 20s -> 100%).
The plain `k8s/` manifests still use a regular Deployment.
```bash
helm upgrade hello-world helm/hello-world --set image.tag=v1-rc   # start a canary
kubectl get rollout hello-world -w                                # watch the steps
kubectl get rs -l app=hello-world                                 # old vs new ReplicaSet
```
With Argo CD, change `image.tag` in `environments/<env>/values.yaml`, push, and the canary runs automatically.
#### `kubectl argo rollouts` plugin (optional, recommended)
```bash
# install
curl -sSfL -o ~/.local/bin/kubectl-argo-rollouts \
  https://github.com/argoproj/argo-rollouts/releases/latest/download/kubectl-argo-rollouts-linux-amd64
chmod +x ~/.local/bin/kubectl-argo-rollouts      # ~/.local/bin must be on your PATH

# use
kubectl argo rollouts get rollout hello-world -n stage --watch   # live tree of ReplicaSets/pods
kubectl argo rollouts list rollouts -A                           # all rollouts
kubectl argo rollouts dashboard                                  # web UI at http://localhost:3100
kubectl argo rollouts promote hello-world -n stage               # skip/approve a pause
kubectl argo rollouts abort hello-world -n stage                 # stop a bad canary and roll back
```

### Access the app
`http://<node-ip>:<nodePort>` (30080 plain/Helm default; 30081/30082/30083 for dev/stage/prod).
On k3s the node IP is the VM IP. On kind use `kubectl port-forward svc/hello-world 8080:80`.

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| Jenkins: `docker: not found` / permission denied on socket | Install Docker CLI in the Jenkins container; mount `/var/run/docker.sock`; run as root or add jenkins to the `docker` group |
| `trivy: not found` in pipeline | Install Trivy on the Jenkins host/container, or run it as `docker run aquasec/trivy image ...` |
| Trivy fails the build | Update the base image / dependencies, or relax `--severity` in the Jenkinsfile |
| `denied: requested access to the resource is denied` on push | Check `dockerhub-creds` and that the image name starts with your Docker Hub user |
| Pod `ImagePullBackOff` | Image tag doesn't exist on Docker Hub (e.g. `dev-latest`/`v1-rc` must be pushed), or wrong repo name |
| Rollout stuck `Paused` | A `pause: {}` step waits for manual promotion (`kubectl argo rollouts promote hello-world -n <env>`, needs the plugin); or give the pause a duration |
| `no matches for kind "Rollout"` | Argo Rollouts CRDs missing; install Argo Rollouts first (see Prerequisites) |
| Pod `CrashLoopBackOff` | `kubectl logs <pod> --previous`; `kubectl describe pod <pod>` |
| NodePort unreachable | Check `kubectl get svc`, firewall for 30000-32767, correct node IP; kind needs port mapping or port-forward |
| NodePort already allocated | Two services use the same nodePort; envs use distinct ports for this reason |
| Argo app `OutOfSync` / `ComparisonError` | Check `repoURL`, branch, path; for private repos add credentials in Argo CD Settings → Repositories |
| `helm install` says name in use | `helm list -A`, then `helm uninstall <name>` |
