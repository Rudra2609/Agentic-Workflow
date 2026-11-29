import re

def wrap(text: str, width: int):
    if width < 1:
        raise ValueError("width must be >= 1")
    paras = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    out = []
    for pi, para in enumerate(paras):
        if pi:
            out.append("")
        line = ""
        for word in para.split():
            pieces = [word[i:i + width] for i in range(0, len(word), width)] if len(word) > width else [word]
            for k, piece in enumerate(pieces):
                if len(pieces) > 1 and k < len(pieces) - 1:
                    if line:
                        out.append(line)
                    out.append(piece)
                    line = ""
                    continue
                if len(pieces) > 1:  # last piece of a split word starts a new line
                    if line:
                        out.append(line)
                    line = piece
                    continue
                if not line:
                    line = piece
                elif len(line) + 1 + len(piece) <= width:
                    line += " " + piece
                else:
                    out.append(line)
                    line = piece
        if line:
            out.append(line)
    return out
