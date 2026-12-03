# Same image the database runs on, so pg_dump/pg_restore always match the
# server's major version and know the pgvector types.
FROM pgvector/pgvector:pg16

RUN apt-get update \
    && apt-get install -y --no-install-recommends rsync curl ca-certificates tzdata \
    && rm -rf /var/lib/apt/lists/*

COPY nexus-backup /usr/local/bin/nexus-backup
RUN chmod +x /usr/local/bin/nexus-backup

ENTRYPOINT ["/usr/local/bin/nexus-backup"]
CMD ["scheduler"]
