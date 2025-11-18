# Use the official OnlyOffice Document Server image as the base
FROM onlyoffice/documentserver

# Copy custom fonts into the image
# This directory contains fonts like NotoSansKR, etc.
COPY my-fonts/ /usr/share/fonts/my-fonts/

# Copy custom plugins into the image
# This directory contains the redocs-plugin, etc.
COPY plugins/ /var/www/onlyoffice/documentserver/web-apps/apps/api/documents/plugins/

# Regenerate the font cache
RUN documentserver-generate-allfonts.sh

ENV DS_PORT=80

EXPOSE 80
