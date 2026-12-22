# Orchard Lens

Orchard Lens helps you explore a batch of orchard photos. It detects apples, lets you filter photos by estimated count and color in plain language, and uses a vision model to compare selected photos side by side.

## Example workflow

1. **Upload photos.** Upload up to 100 JPEG, PNG, or WebP photos (20 MB each), or open the sample batch.

   ![Orchard Lens photo upload and batch status](docs/screenshots/upload-annotated.png)

2. **Inspect YOLO detections.** Once processing finishes, click a filename in the results to see the original photo with a box around each detected apple.

   ![Orchard photo preview with YOLO detection boxes around apples](docs/screenshots/yolo.png)

3. **Filter the batch.** In the example, “Show photos with more than 30 apples and almost all red apples” narrowed 100 photos to eight.

   ![Batch results showing eight matches from a count and color search](docs/screenshots/filter-annotated.png)

4. **Compare and save.** Select two or three photos and ask, “What differences in framing, background trees, or fallen fruit might explain why one looks more loaded?” The example photos had similar predicted counts (38, 36, and 34). The vision model pointed to fallen fruit and camera framing as possible reasons they looked different. **Save comparison** downloads the answer and original photos in one HTML file you can open offline.

   ![Three selected orchard photos and the vision model’s comparison](docs/screenshots/compare-annotated.png)

## Run locally

1. Start Docker with the Compose plugin. The worker uses the trained checkpoint at `models/best.pt`. To use another compatible checkpoint, set `ORCHARD_MODEL_FILE` to its path.
2. If you need a local config, copy `.env.example` to `.env`. Set `GROQ_API_KEY` to enable vision comparisons and searches that require the text model.
3. From the repository root, run:

   ```bash
   docker compose up --build -d
   ```

Open [Orchard Lens](http://127.0.0.1:8080). The first build downloads the CPU inference dependencies. If port 8080 is taken, set `ORCHARD_PORT` in `.env`.

### Try the sample batch

Download and extract the MinneApple detection test images to `data/extracted/detection/test/images/` or set `ORCHARD_DEMO_IMAGES_DIR` to their location. [MinneApple dataset](https://github.com/nicolaihaeni/MinneApple)

Start the app and seed the sample batch in one command:

```bash
docker compose --profile demo up --build -d
```

Once the worker processes the 12 sample photos, click **Try sample photos**. If the stack is already running, use `docker compose run --rm demo` to seed it.

Use `docker compose logs -f worker` to follow processing and `docker compose down` to stop the app while keeping its named volumes.

## How it works

Nginx serves the Vite frontend and proxies requests to FastAPI. Celery workers consume Redis jobs and run the fine-tuned YOLO26n detector. PostgreSQL stores the batch records, counts, and detection boxes. When a color search needs new estimates, a worker runs CLIP on the detected apple crops and saves the color counts for later searches. Groq handles text parsing when needed and receives the selected photos for vision comparisons.

## Model evaluation

On 331 held-out MinneApple detection photos, the checkpoint used by the app averaged **6.05 apples of absolute count error per photo** (RMSE **7.82**) and achieved **68.77% detection F1** at a box-matching IoU of 0.5. Counts describe each full photo and can include fallen fruit or apples on background trees. [Evaluation notebook](orchard640.ipynb)
