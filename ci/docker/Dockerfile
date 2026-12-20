ARG NODE_VERSION
ARG PYTHON_VERSION
FROM node:${NODE_VERSION}-bookworm-slim AS node
FROM python:${PYTHON_VERSION}-slim-bookworm
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules/npm /opt/npm
RUN apt-get update && apt-get install -y --no-install-recommends \
    git cron build-essential pkg-config libmariadb-dev mariadb-client redis-tools curl \
    libffi-dev libssl-dev libjpeg-dev zlib1g-dev libldap2-dev libsasl2-dev \
    libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 libcairo2 libgl1 libglib2.0-0 \
    && node /opt/npm/bin/npm-cli.js install -g --prefix /usr/local yarn@1.22.22 \
    && ln -s /opt/npm/bin/npm-cli.js /usr/local/bin/npm \
    && pip install --no-cache-dir frappe-bench==5.31.1 uv \
    && useradd --create-home --shell /bin/bash frappe
USER frappe
WORKDIR /home/frappe
ARG FRAPPE_REF
ARG ERP_REF
ENV CI=true PYTHONDONTWRITEBYTECODE=1
RUN bench init --frappe-branch "$FRAPPE_REF" --python /usr/local/bin/python \
    --skip-assets --skip-redis-config-generation frappe-bench
WORKDIR /home/frappe/frappe-bench
RUN bench get-app --skip-assets --branch "$ERP_REF" erpnext https://github.com/frappe/erpnext \
    && bench build
COPY --chown=frappe:frappe asysia_inventory apps/asysia_inventory/asysia_inventory
COPY --chown=frappe:frappe pyproject.toml license.txt README.md apps/asysia_inventory/
RUN bench pip install --no-deps -e ./apps/asysia_inventory \
    && python -c "from pathlib import Path; p = Path('sites/apps.txt'); p.write_text(p.read_text().rstrip() + '\nasysia_inventory\n')" \
    && bench build --app asysia_inventory
COPY ci/docker/entry.sh ci/docker/provision.py /opt/qa/
CMD ["bash", "/opt/qa/entry.sh"]
