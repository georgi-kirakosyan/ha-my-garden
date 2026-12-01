FROM python:3.12-slim

ARG BUILD_VERSION="0.1.2"

LABEL \
    org.opencontainers.image.title="My Garden" \
    org.opencontainers.image.description="Visual plant catalog, seasonal care hub, photo archive, and full-featured MCP server backed by SQLite." \
    org.opencontainers.image.source="https://github.com/georgi-kirakosyan/ha-my-garden" \
    org.opencontainers.image.version="${BUILD_VERSION}" \
    io.hass.name="My Garden" \
    io.hass.description="Visual plant catalog, seasonal care hub, photo archive, and full-featured MCP server backed by SQLite." \
    io.hass.type="addon" \
    io.hass.version="${BUILD_VERSION}"

RUN pip install --no-cache-dir Pillow pillow-heif

WORKDIR /app

COPY app/ /app/
COPY run.sh /run.sh
RUN chmod +x /run.sh

EXPOSE 8080

CMD ["/run.sh"]
