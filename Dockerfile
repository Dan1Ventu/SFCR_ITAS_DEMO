# Usa un'immagine base leggera di Python
FROM python:3.10-slim

# Impedisce a Python di generare file .pyc e assicura che i log siano inviati immediatamente
ENV PYTHONDONTWRITEBYTECODE 1
ENV PYTHONUNBUFFERED 1

# Imposta la directory di lavoro nel container
WORKDIR /app

# Installa le dipendenze di sistema necessarie
RUN apt-get update && apt-get install -y \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Copia il file dei requisiti e installa le librerie
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copia tutto il contenuto della cartella locale nel container
COPY . .

# Cloud Run assegna automaticamente una porta tramite la variabile d'ambiente PORT (solitamente 8080)
# Streamlit deve essere configurato per ascoltare su questa porta e su 0.0.0.0
EXPOSE 8080

# Comando per avviare Streamlit
CMD ["streamlit", "run", "app.py", "--server.port=8080", "--server.address=0.0.0.0"]