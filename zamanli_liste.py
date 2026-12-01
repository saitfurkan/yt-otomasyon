import youtube_upload as yu
for v in yu.scheduled(with_public=True):
    print(v[0], "|", v[1][:70], "|", v[3])
