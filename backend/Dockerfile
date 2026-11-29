FROM python:3.11-slim

WORKDIR /app

# INSTALL_DEV=true (por defecto) instala tambien las herramientas de prueba (pytest). Imagen sin ellas:
#   docker compose build --build-arg INSTALL_DEV=false backend
ARG INSTALL_DEV=true

COPY requirements.txt requirements-dev.txt ./
RUN if [ "$INSTALL_DEV" = "true" ]; then \
        pip install --no-cache-dir -r requirements-dev.txt; \
    else \
        pip install --no-cache-dir -r requirements.txt; \
    fi

COPY . .

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
