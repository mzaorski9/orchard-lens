FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 orchard \
    && install -d -o orchard -g orchard /app/data/uploads /home/orchard/.cache/clip

WORKDIR /app/backend

COPY requirements.lock.txt ./
# Install the CPU builds of the locked torch and torchvision versions first.
RUN grep -E '^(torch|torchvision)==' requirements.lock.txt > /tmp/torch-cpu.txt \
    && pip install --no-deps --index-url https://download.pytorch.org/whl/cpu -r /tmp/torch-cpu.txt \
    && pip install -r requirements.lock.txt \
    && pip check \
    && rm /tmp/torch-cpu.txt

COPY alembic.ini ./
COPY app ./app
COPY migrations ./migrations

USER orchard
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
