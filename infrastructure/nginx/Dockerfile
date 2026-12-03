FROM nginx:1.28-alpine

RUN apk update \
    && apk del \
        nginx-module-acme \
        nginx-module-geoip \
        nginx-module-image-filter \
        nginx-module-njs \
        nginx-module-xslt \
    && apk upgrade --available \
    && apk add --no-cache --upgrade nginx=1.28.3-r11 \
    && rm -rf /var/cache/apk/*

COPY default.conf /etc/nginx/http.d/default.conf

EXPOSE 80 443

# Allow Nginx to create temporary request-body files under restricted capabilities.
RUN chmod 755 /var/lib/nginx \
    && chmod 1777 /var/lib/nginx/tmp

# Prepare Nginx runtime directories.
RUN mkdir -p /run/nginx \
    && chmod 1777 /run/nginx
