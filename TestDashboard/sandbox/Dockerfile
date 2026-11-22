FROM ubuntu:24.04

RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y \
       apache2 curl \
    && rm -rf /var/lib/apt/lists/* \
    && printf 'ServerName localhost\n' > /etc/apache2/conf-available/servername.conf \
    && a2enconf servername \
    && printf 'copilot-sandbox-healthy\n' > /var/www/html/health \
    && chown root:root /var/www/html \
    && chmod 0755 /var/www/html

CMD ["apachectl", "-D", "FOREGROUND"]
