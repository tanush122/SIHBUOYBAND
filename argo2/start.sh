#!/usr/bin/env bash
set -e

# Start Ollama in the background
ollama serve &

# Wait for Ollama to be reachable
echo "Waiting for Ollama to start..."
for i in {1..40}; do
  if curl -s http://127.0.0.1:11434/api/tags >/dev/null; then
    echo "Ollama is up."
    break
  fi
  sleep 1
done

# Pull models at runtime (safe because server is running now)
echo "Pulling models..."
ollama pull llava:latest || true
ollama pull llama3:latest || true

# Start FastAPI on the port required by Spaces
exec uvicorn app:app --host 0.0.0.0 --port ${PORT:-7860}
#!/usr/bin/env bash
set -e
export OLLAMA_MODELS=${OLLAMA_MODELS:-/app/.ollama}
export OLLAMA_HOME=${OLLAMA_HOME:-/app/.ollama}

mkdir -p "$OLLAMA_MODELS"
chmod -R 777 /app/.ollama 
ollama serve &

echo "Waiting for Ollama to start..."
for i in {1..60}; do
  if curl -s http://127.0.0.1:11434/api/tags >/dev/null; then
    echo "Ollama is up."
    break
  fi
  sleep 1
done

echo "Pulling models..."
ollama pull llava:latest || true
ollama pull llama3:latest || true

exec uvicorn app:app --host 0.0.0.0 --port ${PORT:-7860}
