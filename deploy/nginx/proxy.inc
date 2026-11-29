# look the container up through Docker's DNS on each request: deploys recreate web with a new address
resolver 127.0.0.11 valid=10s ipv6=off;
set $upstream http://web:8000;
proxy_pass $upstream;
proxy_set_header Host $host;
proxy_set_header X-Forwarded-Proto $scheme;
# overwrite, not append: Django takes the first address for the sync button limit
proxy_set_header X-Forwarded-For $remote_addr;
proxy_set_header X-Real-IP $remote_addr;
proxy_read_timeout 60s;
