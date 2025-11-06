FROM onlyoffice/documentserver

# Copy the custom fonts into the image
COPY my-fonts/ /usr/share/fonts/my-fonts/

# Update font cache and restart services
RUN documentserver-generate-allfonts.sh