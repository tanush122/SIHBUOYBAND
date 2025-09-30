FROM ubuntu:22.04
ENV DEBIAN_FRONTEND=noninteractive
ENV OLLAMA_HOST=0.0.0.0:11434
ENV PORT=7860

RUN apt-get update && apt-get install -y \
    curl git ca-certificates python3-pip \
 && rm -rf /var/lib/apt/lists/*

# Install Ollama
RUN curl -fsSL https://ollama.ai/install.sh | sh

# App files
WORKDIR /app
COPY requirements.txt /app/requirements.txt
RUN pip3 install --no-cache-dir -r requirements.txt

COPY app.py /app/app.py
COPY start.sh /app/start.sh
RUN chmod +x /app/start.sh

EXPOSE 11434
EXPOSE 7860

CMD ["/app/start.sh"]

ENV OLLAMA_HOST=0.0.0.0:11434
ENV OLLAMA_MODELS=/app/.ollama
ENV OLLAMA_HOME=/app/.ollama
RUN mkdir -p /app/.ollama && chown -R root:root /app/.ollama
