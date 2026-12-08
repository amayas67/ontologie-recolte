# Ontologie « Récolte » — image du serveur Linked Data réel
# Construire :  docker build -t ontologie-recolte .
# Lancer    :  docker run -p 8000:8000 ontologie-recolte
#               -> http://localhost:8000  (console SPARQL, /hassad, /doc, /sparql)
FROM python:3.12-slim

WORKDIR /app

# Le graphe vivant est écrit dans /app (recolte_web.ttl) : volume optionnel
# pour conserver les soumissions entre les redémarrages :
#   docker run -v $(pwd)/data:/app/data ontologie-recolte
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY recolte.ttl recolte.owl recolte_infere.ttl ./
COPY endpoint.py ./

ENV PORT=8000
EXPOSE 8000

# gunicorn = serveur WSGI de production (1 worker : le graphe vivant est en mémoire)
CMD ["sh", "-c", "gunicorn --workers 1 --threads 4 --timeout 120 -b 0.0.0.0:${PORT} endpoint:app"]
