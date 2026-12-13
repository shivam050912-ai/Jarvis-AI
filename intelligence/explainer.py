def explain(item, detailed=False):
    if not detailed:
        sections = [
            ("Overview", "summary"),
            ("Purpose", "purpose"),
            ("Example", "syntax"),
            ("Understanding the example", "example")
        ]
        output = [item["topic"]]

        for heading, field in sections:
            value = item.get(field, "")
            if value:
                output.extend(["", heading + ":", value])

        return "\n".join(output)

    sections = [
        ("1. What is it?", "summary"),
        ("2. Why is it used?", "purpose"),
        ("3. Syntax and code example:", "syntax"),
        ("4. Understanding the example:", "example"),
        ("5. When should you use it?", "when_to_use"),
        ("6. Important things to remember:", "cautions")
    ]

    output = [f"DETAILED EXPLANATION: {item['topic']}"]

    for heading, field in sections:
        value = item.get(field, "")
        if value:
            output.extend(["", heading, value])

    return "\n".join(output)
