#!/bin/sh
# usage: encode.sh quick en  -> web/public/intro/quick-en.{mp4,webm,jpg,vtt}
set -e
K=$1; L=$2; D=$(dirname "$0")/build/$L/$K; O=$(dirname "$0")/../web/public/intro; mkdir -p "$O"
ffmpeg -y -loglevel error -i "$D/raw.mp4" -c:v libx264 -profile:v main -pix_fmt yuv420p -preset veryfast -crf ${CRF:-27} -r 24 -g 48 -c:a aac -b:a 64k -ac 1 -movflags +faststart "$O/$K-$L.mp4"
ffmpeg -y -loglevel error -i "$D/raw.mp4" -c:v libvpx-vp9 -crf ${WCRF:-36} -b:v 0 -row-mt 1 -deadline good -cpu-used 4 -pix_fmt yuv420p -c:a libopus -b:a 40k -ac 1 "$O/$K-$L.webm"
ffmpeg -y -loglevel error -ss 3.9 -i "$D/raw.mp4" -frames:v 1 -vf scale=720:720 -q:v 6 "$O/$K-$L.jpg"
cp "$D/intro.vtt" "$O/$K-$L.vtt"
