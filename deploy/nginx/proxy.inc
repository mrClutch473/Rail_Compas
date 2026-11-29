proxy_pass http://web:8000;
proxy_set_header Host $host;
proxy_set_header X-Forwarded-Proto $scheme;
# overwrite, not append: Django takes the first address for the sync button limit
proxy_set_header X-Forwarded-For $remote_addr;
proxy_set_header X-Real-IP $remote_addr;
proxy_read_timeout 60s;
