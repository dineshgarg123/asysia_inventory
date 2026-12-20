#!/usr/bin/env bash
set -euo pipefail
[[ "${ASYSIA_ISOLATED:-}" == fresh-install && "$PWD" == /home/frappe/frappe-bench ]]
site=asysia-qa.localhost
[[ ! -e "sites/$site" ]]
bench set-config -g db_host db
for key in redis_cache redis_queue redis_socketio; do
    bench set-config -g "$key" redis://redis:6379
done
bench new-site "$site" --db-name asysia_ci --db-host db --mariadb-user-host-login-scope='%' \
    --db-root-username root --db-root-password "${QA_ROOT:?}" --admin-password "$(python -c 'import secrets; print(secrets.token_hex(24))')"
unset QA_ROOT
bench --site "$site" install-app erpnext
bench --site "$site" install-app asysia_inventory
bench --site "$site" migrate
bench --site "$site" clear-cache
bench --site "$site" list-apps
bench --site "$site" execute asysia_inventory.services.compatibility.check_site
bench --site "$site" execute asysia_inventory.tests.security_check.guest
(cd sites && ../env/bin/python /opt/qa/provision.py)
bench --site "$site" execute asysia_inventory.tests.site_check.verify --kwargs '{"company":"ASYSIA QA","days":1}'
# Repeat schema synchronization with populated records and re-check security.
bench --site "$site" migrate
bench --site "$site" clear-cache
(cd sites && ../env/bin/python /opt/qa/provision.py --verify)
