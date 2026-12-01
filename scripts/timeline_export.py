"""Convert edited frame timings into the renderers' existing input formats."""


def items(edl, track):
    return next((t.get("itens", []) for t in edl.get("trilhas", []) if t.get("id") == track), [])


def timeline_to_breakdown(edl):
    fps = float(edl["fps"])
    return {"shots": [
        {"start": item["t0"] / fps, "end": item["t1"] / fps}
        for item in items(edl, "fundos") if not item.get("oculto") and item["t0"] < item["t1"]
    ]}


def timeline_to_srt(edl):
    fps = float(edl["fps"])

    def timestamp(frame):
        millis = round(frame * 1000 / fps)
        hours, millis = divmod(millis, 3600000)
        minutes, millis = divmod(millis, 60000)
        seconds, millis = divmod(millis, 1000)
        return f"{hours:02}:{minutes:02}:{seconds:02},{millis:03}"

    captions = [i for i in items(edl, "legendas") if not i.get("oculto") and i["t0"] < i["t1"]]
    return "\n\n".join(
        f'{n}\n{timestamp(item["t0"])} --> {timestamp(item["t1"])}\n{item.get("param", {}).get("texto", "")}'
        for n, item in enumerate(captions, 1)
    )
