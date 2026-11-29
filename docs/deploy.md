# Deploying to Google Cloud Run

One container, scale to zero, at most one instance (job state lives in that instance). CPU stays allocated while the
instance is up, so background jobs (about 2 minutes per recipe) finish after the response is sent. Recipes and MP3s
live in a Cloud Storage bucket mounted at `/data`.

```bash
PROJECT=<gcp-project-id>          # the project that owns the Gemini key
REGION=asia-south1                # Mumbai, the closest region to Sri Lanka
BUCKET=$PROJECT-sinhala-recipes

gcloud config set project $PROJECT
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com storage.googleapis.com
gcloud storage buckets create gs://$BUCKET --location=$REGION --uniform-bucket-level-access

gcloud run deploy sinhala-recipes --source . --region $REGION \
  --allow-unauthenticated \
  --execution-environment gen2 --no-cpu-throttling --min-instances 0 --max-instances 1 \
  --cpu 1 --memory 1Gi --timeout 300 --concurrency 40 \
  --add-volume name=data,type=cloud-storage,bucket=$BUCKET \
  --add-volume-mount volume=data,mount-path=/data \
  --set-env-vars "GEMINI_API_KEY=...,APP_PASSWORD=...,DATA_DIR=/data,GOOGLE_CLOUD_PROJECT=$PROJECT"
```

`--allow-unauthenticated` makes the service reachable from a phone; the app itself asks for the password on the
sender's side, and the chef's pages are only reachable by their unguessable link (ADR-0008).

Models per stage come from the defaults in `app/gemini.py` (ADR-0010). Don't set `TEXT_MODELS` on the service: it
overrides the per-stage defaults for every text stage. To move an older deployment over, add `--remove-env-vars TEXT_MODELS`.

Cost: scale-to-zero means the instance is billed only while it is up (≈ USD 0.07 per hour of activity, mostly inside
Cloud Run's free tier). Gemini is ≈ USD 0.17–0.25 per recipe and ≈ USD 0.01 per question.

Logs are JSON on stdout and land in Cloud Logging; see [observability.md](observability.md) for where to look.
`GOOGLE_CLOUD_PROJECT` lets each line join its request's trace.
