"""Read-only navigation and source-text sections for the evidence reader."""
import re


def source_preview(text, limit=240):
    """Preview the opening paragraph without cutting words or showing stray bullets."""
    if not text or not text.strip():
        return ''
    opening, *remaining = re.split(r'\r?\n', text.strip(), maxsplit=1)
    opening = opening.strip()
    if len(opening) > limit:
        # Include only words that fit entirely before the limit.
        ends = [match.end() for match in re.finditer(r'\S+', opening) if match.end() <= limit]
        return opening[:ends[-1]] + '…' if ends else '…'
    return opening + ('…' if remaining and remaining[0].strip() else '')


def news_sections(text):
    """Slice the original digest at short standalone headings, without summarizing.

    Every source character is retained: joining section bodies reconstructs the
    original text. Unstructured text remains a single section.
    """
    if not text:
        return []
    starts = [(0, 'Overview')]
    for match in re.finditer(r'(?:\A|(?<=\n)\n[ \t\n]*)([^\n]+)(?=\n|\Z)', text):
        heading = match.group(1).strip()
        offset = match.start(1)
        if (0 < len(heading) <= 100 and len(heading.split()) <= 14
                and not re.search(r'[.!?;]$', heading) and not re.search(r'[<>]', heading)
                and not re.match(r'(?:[-*•]|\d+[.)])\s', heading)):
            if offset == 0:
                starts[0] = (0, heading)
            else:
                starts.append((offset, heading))
    return [(title, text[start:(starts[i+1][0] if i+1 < len(starts) else len(text))])
            for i, (start, title) in enumerate(starts)]


def focus_filing_date(state, day):
    """Explicitly focus an actual filing date; never move the research interval."""
    if not state['start'] <= day <= state['end']:
        raise ValueError('Choose a filing date within the selected research interval.')
    state.update(focus_date=day, scope='Selected date')
