#!/bin/bash

# 1. Compress all important folders into a temporary zip file
sudo tar -czf /tmp/pi_backup.tar.gz /etc/pihole /etc/dnsmasq.d /etc/unbound/unbound.conf.d /home/russogarcia

# 2. Upload the file to a new folder called "PiBackup" in your Google Drive
rclone copy /tmp/pi_backup.tar.gz gdrive:PiBackup

# 3. Delete the temporary file from the Pi to save space
rm /tmp/pi_backup.tar.gz

sudo rm /tmp/pi_backup.tar.gz
