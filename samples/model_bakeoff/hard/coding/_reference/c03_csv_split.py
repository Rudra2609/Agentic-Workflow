def split_csv_line(line: str) -> list[str]:
    fields, i, n = [], 0, len(line)
    while True:
        if i < n and line[i] == '"':
            i += 1
            buf = []
            while True:
                if i >= n:
                    raise ValueError("unterminated quote")
                ch = line[i]
                if ch == '"':
                    if i + 1 < n and line[i + 1] == '"':
                        buf.append('"'); i += 2; continue
                    i += 1
                    break
                buf.append(ch); i += 1
            fields.append("".join(buf))
            if i < n and line[i] != ",":
                raise ValueError("text after closing quote")
        else:
            j = line.find(",", i)
            end = n if j == -1 else j
            field = line[i:end]
            if '"' in field:
                raise ValueError("quote in unquoted field")
            fields.append(field)
            i = end
        if i >= n:
            return fields
        i += 1  # skip comma
        if i == n:
            fields.append("")
            return fields
