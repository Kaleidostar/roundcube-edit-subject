# Official Roundcube images plus the directories the tests share with the
# runner. All supported bases are pinned here; RC_STAGE selects exactly one.
ARG RC_STAGE=rc177

FROM roundcube/roundcubemail:1.7.7-apache@sha256:65a1481cbf7517c35c1eb8e3ff533839fcce05dfb0c88de27bc6b1d1d09b1894 AS rc177
FROM roundcube/roundcubemail:1.6.22-apache@sha256:3fd8f12de55bc1df814334967676d09dcd0a3eb7b4b54f214711ecb4b6bb3d80 AS rc1622

# There is no official image of 1.4.15, the last one of that series is
# 1.4.13 (PHP 7.4). Its Roundcube is replaced by the release archive of
# 1.4.15, unpacked the way the official Dockerfile does it. The checksum is
# the one of the archive whose signature by the Roundcube developers
# (key F3E4 C04B B3DB 5D42 15C4 5F7F 5AB2 BAA1 41C4 F7D5) was verified.
FROM roundcube/roundcubemail:1.4.13-apache@sha256:3d24fb7130748a3222c2a300ee3de9ca1519949486f0686354e79d2a1c08580c AS rc1415
ADD --checksum=sha256:d024551a63c28cc3943c410ba5693ddd389f7215d46f3854bd2e7920e81a021f \
    https://github.com/roundcube/roundcubemail/releases/download/1.4.15/roundcubemail-1.4.15-complete.tar.gz \
    /tmp/roundcubemail.tar.gz
RUN rm -rf /usr/src/roundcubemail \
 && mkdir /usr/src/roundcubemail \
 && tar -xf /tmp/roundcubemail.tar.gz -C /usr/src/roundcubemail --strip-components=1 --no-same-owner \
 && rm -rf /tmp/roundcubemail.tar.gz /usr/src/roundcubemail/installer \
 && chown -R www-data:www-data /usr/src/roundcubemail/logs \
 && grep -q "define('RCMAIL_VERSION', '1.4.15')" /usr/src/roundcubemail/program/include/iniset.php

FROM ${RC_STAGE}
RUN mkdir -p /var/roundcube/logs /var/roundcube/temp /var/roundcube/testctl \
 && chown www-data:www-data /var/roundcube/logs /var/roundcube/temp /var/roundcube/testctl \
 && chmod 0750 /var/roundcube/temp
