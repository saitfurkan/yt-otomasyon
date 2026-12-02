import youtube_upload as yu
for v in yu.scheduled(with_public=True):
    if "Tetik" in v[1] or "#shorts" in v[1].lower(): print(v[0], "|", v[1][:60], "|", v[3])
