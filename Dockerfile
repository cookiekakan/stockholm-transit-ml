FROM python:3.14-slim

WORKDIR /app

# Install uv
RUN pip install --no-cache-dir uv

# Copy project files
COPY . .

# Install project dependencies from uv.lock
RUN uv sync --frozen --no-dev

# Use the virtual enviroment created by uv
ENV PATH="/app/.venv/bin:$PATH"

# Show python outpu directly in Docker logs
ENV PYTHONUNBUFFERED=1

ENTRYPOINT ["python"]

CMD ["src/pipelines/run_koda_range.py", "--help"]
