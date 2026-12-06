FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
COPY voxstream ./voxstream
COPY ui ./ui
RUN pip install --no-cache-dir . && apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*
# weights are not baked in: mount ./models (kokoro-v1.0.onnx + voices-v1.0.bin, see README)
ENV VOXSTREAM_MODELS=/models
EXPOSE 8765
CMD ["uvicorn", "voxstream.server:app", "--host", "0.0.0.0", "--port", "8765"]
