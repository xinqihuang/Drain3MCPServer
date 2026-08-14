FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir .

RUN useradd --create-home --uid 10001 mcp && mkdir -p /data && chown mcp:mcp /data
USER mcp

ENV DRAIN3_MCP_STATE_PATH=/data/drain3_state.bin
EXPOSE 8000

ENTRYPOINT ["drain3-mcp-server"]
CMD ["--transport", "streamable-http", "--host", "0.0.0.0", "--port", "8000"]

