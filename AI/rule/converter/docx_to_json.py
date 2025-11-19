
"""
DOCX -> JSON converter (enhanced)
- Unified return contract to match HWPX pipeline
- Returns: {"flattened": dict, "merged": dict, "paths": {...}, "index": {...}}
- Writes: flattened_document.json, merged_json.json, index.json (under out_dir)
- Features:
  * Styles inheritance (docDefaults, paragraph/run styles)
  * Line spacing parsing (w:spacing@line + @lineRule)
  * Numbering (word/numbering.xml): numId/ilvl -> format, text (1., ①, 가., • ...)
  * Section properties (w:sectPr): margins, page size/orientation
  * Relationships resolve (document.xml.rels): image relId -> media path
  * Tables (w:tbl) and textboxes (txbxContent) flattened to paragraphs
  * Breaks/tabs/hyperlinks processed
  * Sections include name field ("word/document.xml") for HWPX parity
  * Index + paths in return
  * debug=True -> include more xmls in merged

Note: standard library only.
"""

import zipfile, io, os, json, re, hashlib
from xml.etree import ElementTree as ET

NS = {
    'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main',
    'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
    'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
    'wp': 'http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing',
    'v': 'urn:schemas-microsoft-com:vml',
    'mc': 'http://schemas.openxmlformats.org/markup-compatibility/2006',
}

def _parse_xml(zf, path):
    try:
        with zf.open(path) as f:
            return ET.parse(f).getroot()
    except KeyError:
        return None

def _xml_to_dict(elem):
    """Very light XML->dict for merged (only tags/attrs/text/children)."""
    if elem is None:
        return None
    d = {'tag': elem.tag, 'attrs': {k:v for k,v in elem.attrib.items()}}
    txt = (elem.text or '').strip()
    if txt:
        d['text'] = txt
    children = []
    for c in list(elem):
        children.append(_xml_to_dict(c))
    if children:
        d['children'] = children
    tail = (elem.tail or '').strip()
    if tail:
        d['tail'] = tail
    return d

def _get_rel_map(zf, rels_path):
    rels = {}
    root = _parse_xml(zf, rels_path)
    if root is None:
        return rels
    for rel in root.findall('.//{http://schemas.openxmlformats.org/package/2006/relationships}Relationship'):
        rId = rel.attrib.get('Id')
        target = rel.attrib.get('Target')
        rels[rId] = target
    return rels

def _text_from_runs(p):
    """Extract text from paragraph, including br/tab/hyperlink."""
    parts = []
    # direct t
    for elem in p.iter():
        tag = elem.tag
        if tag == f"{{{NS['w']}}}t":
            parts.append(elem.text or '')
        elif tag == f"{{{NS['w']}}}tab":
            parts.append('\\t')
        elif tag == f"{{{NS['w']}}}br":
            parts.append('\\n')
        elif tag == f"{{{NS['w']}}}cr":
            parts.append('\\n')
    return ''.join(parts)

def _read_doc_defaults(styles_root):
    """Return run default and para default from docDefaults."""
    res = {'rPrDefault': {}, 'pPrDefault': {}}
    if styles_root is None: 
        return res
    dd = styles_root.find('w:docDefaults', NS)
    if dd is None: 
        return res
    rdef = dd.find('w:rPrDefault/w:rPr', NS)
    if rdef is not None:
        res['rPrDefault'] = _read_rPr(rdef)
    pdef = dd.find('w:pPrDefault/w:pPr', NS)
    if pdef is not None:
        res['pPrDefault'] = _read_pPr(pdef)
    return res

def _read_rPr(rPr):
    info = {}
    if rPr is None:
        return info
    # font
    rfonts = rPr.find('w:rFonts', NS)
    if rfonts is not None:
        for k in ('ascii','hAnsi','eastAsia','cs'):
            v = rfonts.attrib.get(f'{{{NS["w"]}}}{k}')
            if v: info.setdefault('font', {})[k] = v
    # size
    sz = rPr.find('w:sz', NS)
    if sz is not None:
        try:
            info['size_half_pt'] = int(sz.attrib.get(f'{{{NS["w"]}}}val'))
        except:
            pass
    # bold / italic / underline
    if rPr.find('w:b', NS) is not None:
        info['bold'] = True
    if rPr.find('w:i', NS) is not None:
        info['italic'] = True
    u = rPr.find('w:u', NS)
    if u is not None:
        info['underline'] = u.attrib.get(f'{{{NS["w"]}}}val', 'single')
    color = rPr.find('w:color', NS)
    if color is not None:
        info['color'] = color.attrib.get(f'{{{NS["w"]}}}val')
    return info

def _read_pPr(pPr):
    info = {}
    if pPr is None:
        return info
    jc = pPr.find('w:jc', NS)
    if jc is not None:
        info['align'] = jc.attrib.get(f'{{{NS["w"]}}}val')
    ind = pPr.find('w:ind', NS)
    if ind is not None:
        for k in ('left','right','firstLine','hanging'):
            v = ind.attrib.get(f'{{{NS["w"]}}}{k}')
            if v is not None:
                info.setdefault('indent', {})[k] = int(v)
    spacing = pPr.find('w:spacing', NS)
    if spacing is not None:
        sp = {}
        for k in ('before','after','line','lineRule'):
            v = spacing.attrib.get(f'{{{NS["w"]}}}{k}')
            if v is not None:
                sp[k] = v
        if sp: info['spacing'] = sp
    sectPr = pPr.find('w:sectPr', NS)
    if sectPr is not None:
        info['sectPr'] = _read_sect_pr(sectPr)
    return info

def _read_sect_pr(sectPr):
    out = {}
    pgMar = sectPr.find('w:pgMar', NS)
    if pgMar is not None:
        margins = {}
        for k in ('top','bottom','left','right','header','footer','gutter'):
            v = pgMar.attrib.get(f'{{{NS["w"]}}}{k}')
            if v is not None:
                margins[k] = int(v)
        out['margins'] = margins
    pgSz = sectPr.find('w:pgSz', NS)
    if pgSz is not None:
        size = {}
        for k in ('w','h','orient'):
            v = pgSz.attrib.get(f'{{{NS["w"]}}}{k}')
            if v is not None:
                size[k] = (int(v) if k in ('w','h') else v)
        out['page_size'] = size
    return out

def _build_styles_map(styles_root):
    """Return dict: styleId -> {'type': 'paragraph'/'character', 'basedOn':..., 'rPr':..., 'pPr':...} and defaults."""
    res = {
        'map': {},
        'defaults': _read_doc_defaults(styles_root),
        'default_para_style_id': None
    }
    if styles_root is None: 
        return res
    for st in styles_root.findall('w:style', NS):
        sid = st.attrib.get(f'{{{NS["w"]}}}styleId')
        typ = st.attrib.get(f'{{{NS["w"]}}}type')
        based = None
        bo = st.find('w:basedOn', NS)
        if bo is not None:
            based = bo.attrib.get(f'{{{NS["w"]}}}val')
        entry = {'type': typ, 'basedOn': based, 'rPr': _read_rPr(st.find('w:rPr', NS)), 'pPr': _read_pPr(st.find('w:pPr', NS))}
        res['map'][sid] = entry
        # detect default paragraph style
        if st.attrib.get(f'{{{NS["w"]}}}default') == '1' and typ == 'paragraph':
            res['default_para_style_id'] = sid
    if res['default_para_style_id'] is None:
        # fallback common ids
        for cand in ('Normal','바탕글','BodyText'):
            if cand in res['map'] and res['map'][cand]['type'] == 'paragraph':
                res['default_para_style_id'] = cand
                break
    return res

def _resolve_style_chain(styles, style_id, typ):
    chain = []
    current = style_id
    while current:
        s = styles['map'].get(current)
        if not s or s.get('type') != typ:
            break
        chain.append(s)
        current = s.get('basedOn')
        if current in (None, style_id):
            break
    return chain

def _apply_run_style(base, add):
    out = dict(base) if base else {}
    for k,v in (add or {}).items():
        if k == 'font':
            out.setdefault('font',{}).update(v)
        else:
            out[k] = v
    return out

def _apply_para_style(base, add):
    out = dict(base) if base else {}
    for k,v in (add or {}).items():
        if k in ('indent','spacing','align','sectPr'):
            out.setdefault(k,{} if isinstance(v,dict) else None)
            if isinstance(v,dict):
                out[k].update(v)
            else:
                out[k] = v
        else:
            out[k] = v
    return out

def _line_spacing_to_percent(spacing_dict):
    # Word stores line as 240 == 1.0 lines (per MS spec). auto: multiple.
    if not spacing_dict: return None
    line = spacing_dict.get('line')
    rule = spacing_dict.get('lineRule')
    if line is None: return None
    try:
        line = int(line)
    except:
        return None
    if rule == 'auto' or rule is None:
        return round((line/240.0)*100)
    return None  # exact -> twips; we leave percent undefined

def _read_numbering(zf):
    """Parse numbering.xml to map (numId, ilvl) -> {'format': 'bullet/decimal/...', 'text': '%1.' etc}"""
    res = {}
    root = _parse_xml(zf, 'word/numbering.xml')
    if root is None:
        return res
    # abstractNumId -> (ilvl -> {numFmt, lvlText})
    abstract = {}
    for absn in root.findall('w:abstractNum', NS):
        aid = absn.attrib.get(f'{{{NS["w"]}}}abstractNumId')
        lvlmap = {}
        for lvl in absn.findall('w:lvl', NS):
            ilvl = lvl.attrib.get(f'{{{NS["w"]}}}ilvl','0')
            fmt = lvl.find('w:numFmt', NS)
            fmtv = fmt.attrib.get(f'{{{NS["w"]}}}val') if fmt is not None else None
            ltxt = lvl.find('w:lvlText', NS)
            ltxtv = ltxt.attrib.get(f'{{{NS["w"]}}}val') if ltxt is not None else None
            lvlmap[ilvl] = {'format': fmtv, 'text': ltxtv}
        abstract[aid] = lvlmap
    # numId -> abstractNumId
    num_to_abs = {}
    for num in root.findall('w:num', NS):
        nid = num.attrib.get(f'{{{NS["w"]}}}numId')
        an = num.find('w:abstractNumId', NS)
        if an is not None:
            num_to_abs[nid] = an.attrib.get(f'{{{NS["w"]}}}val')
    # combine
    for nid, aid in num_to_abs.items():
        lvls = abstract.get(aid, {})
        for ilvl, meta in lvls.items():
            res[(nid, ilvl)] = meta
    return res

def _paragraph_to_flat(p, styles, num_map):
    """Return dict with text + paragraph/run styles resolved, and list metadata."""
    flat = {'text': _text_from_runs(p)}
    # paragraph style chain
    pPr = p.find('w:pPr', NS)
    para_style_id = None
    para_props = {}
    if pPr is not None:
        st = pPr.find('w:pStyle', NS)
        if st is not None:
            para_style_id = st.attrib.get(f'{{{NS["w"]}}}val')
        para_props = _read_pPr(pPr)
    # resolve default paragraph style
    chain = []
    if para_style_id:
        chain = _resolve_style_chain(styles, para_style_id, 'paragraph')
    else:
        default_id = styles.get('default_para_style_id')
        if default_id:
            chain = _resolve_style_chain(styles, default_id, 'paragraph')
    resolved_para = styles['defaults'].get('pPrDefault', {})
    for c in reversed(chain):
        resolved_para = _apply_para_style(resolved_para, c.get('pPr'))
    resolved_para = _apply_para_style(resolved_para, para_props)
    flat['para'] = resolved_para

    # numbering
    if pPr is not None:
        numPr = pPr.find('w:numPr', NS)
        if numPr is not None:
            ilvl = numPr.find('w:ilvl', NS)
            numId = numPr.find('w:numId', NS)
            ilvlv = ilvl.attrib.get(f'{{{NS["w"]}}}val') if ilvl is not None else '0'
            nidv = numId.attrib.get(f'{{{NS["w"]}}}val') if numId is not None else None
            if nidv:
                meta = num_map.get((nidv, ilvlv), {})
                flat['list'] = {'numId': nidv, 'ilvl': ilvlv, 'format': meta.get('format'), 'text': meta.get('text')}

    # runs (with run styles inheritance)
    runs = []
    # build run defaults
    run_default = styles['defaults'].get('rPrDefault', {})
    for r in p.findall('w:r', NS):
        rPr = r.find('w:rPr', NS)
        rprops = _read_rPr(rPr)
        # run style chain
        rStyle = rPr.find('w:rStyle', NS) if rPr is not None else None
        rStyleId = rStyle.attrib.get(f'{{{NS["w"]}}}val') if rStyle is not None else None
        r_chain = []
        if rStyleId:
            r_chain = _resolve_style_chain(styles, rStyleId, 'character')
        # merge
        resolved_run = run_default
        for c in reversed(r_chain):
            resolved_run = _apply_run_style(resolved_run, c.get('rPr'))
        resolved_run = _apply_run_style(resolved_run, rprops)
        # size in pt
        if 'size_half_pt' in resolved_run:
            resolved_run['size_pt'] = round(resolved_run['size_half_pt']/2.0,2)
        txt = ''.join(t.text or '' for t in r.findall('w:t', NS))
        if r.find('w:tab', NS) is not None:
            txt = '\\t' + txt
        for _ in r.findall('w:br', NS):
            txt += '\\n'
        runs.append({'text': txt, 'style': resolved_run})
    if runs:
        flat['runs'] = runs

    # convenience: line_spacing_percent if available
    sp = resolved_para.get('spacing')
    perc = _line_spacing_to_percent(sp)
    if perc is not None:
        flat.setdefault('derived', {})['line_spacing_percent'] = perc

    return flat

def _flatten_tables(body):
    """Extract paragraphs including inside tables and textboxes."""
    paras = []
    if body is None:
        return paras
    for p in body.findall('w:p', NS):
        paras.append(p)
    for tbl in body.findall('w:tbl', NS):
        for tc in tbl.findall('.//w:tc', NS):
            for p in tc.findall('w:p', NS):
                paras.append(p)
    for tx in body.findall('.//w:txbxContent', NS):
        for p in tx.findall('w:p', NS):
            paras.append(p)
    return paras

def convert_docx_to_json(docx_path, out_dir, debug=False):
    """
    Convert a DOCX file to a unified JSON bundle.
    Returns: {"flattened": dict, "merged": dict, "paths": {...}, "index": {...}}
    """
    if not os.path.exists(out_dir):
        os.makedirs(out_dir, exist_ok=True)

    with zipfile.ZipFile(docx_path) as zf:
        doc_root = _parse_xml(zf, 'word/document.xml')
        styles_root = _parse_xml(zf, 'word/styles.xml')
        numbering_root = _parse_xml(zf, 'word/numbering.xml')
        rels_map = _get_rel_map(zf, 'word/_rels/document.xml.rels')

        styles = _build_styles_map(styles_root)
        num_map = _read_numbering(zf)

        flattened = {
            "sections": [
                {"name": "word/document.xml", "content": {"paragraphs": []}}
            ],
            "page": {},
        }
        index = {
            "sections": ["word/document.xml"],
            "images": [],
            "images_count": 0
        }

        # section (page) data from last sectPr in doc
        sect = doc_root.find('.//w:sectPr', NS) if doc_root is not None else None
        if sect is not None:
            flattened['page'] = _read_sect_pr(sect)

        # paragraphs (including tables + textboxes)
        body = doc_root.find('w:body', NS) if doc_root is not None else None
        paras = _flatten_tables(body)
        for p in paras:
            flat = _paragraph_to_flat(p, styles, num_map)
            flattened['sections'][0]['content']['paragraphs'].append(flat)

        # resolve images from relationships
        embed_ids = set()
        if body is not None:
            for blip in body.findall(".//a:blip", NS):
                rid = blip.attrib.get(f'{{{NS["r"]}}}embed')
                if rid:
                    embed_ids.add(rid)
        for rid in embed_ids:
            target = rels_map.get(rid)
            if target:
                media_path = f"word/{target}" if not target.startswith("word/") else target
                index["images"].append({"rId": rid, "target": media_path})
        index["images_count"] = len(index["images"])

        # merged (lightweight): include key XMLs; if debug -> include all word/*.xml
        merged = {}
        def add_merged(key, path):
            root = _parse_xml(zf, path)
            merged[key] = _xml_to_dict(root)

        add_merged("document", "word/document.xml")
        if styles_root is not None:
            add_merged("styles", "word/styles.xml")
        if numbering_root is not None:
            add_merged("numbering", "word/numbering.xml")
        merged["rels"] = _get_rel_map(zf, "word/_rels/document.xml.rels")

        if debug:
            for name in zf.namelist():
                if name.startswith("word/") and name.endswith(".xml"):
                    key = name.replace("word/","").replace(".xml","")
                    if key not in merged:
                        try:
                            add_merged(key, name)
                        except Exception:
                            pass

        # write files
        flattened_path = os.path.join(out_dir, "flattened_document.json")
        merged_path    = os.path.join(out_dir, "merged_json.json")
        index_path     = os.path.join(out_dir, "index.json")

        with open(flattened_path, "w", encoding="utf-8") as f:
            json.dump(flattened, f, ensure_ascii=False, indent=2)
        with open(merged_path, "w", encoding="utf-8") as f:
            json.dump(merged, f, ensure_ascii=False, indent=2)
        with open(index_path, "w", encoding="utf-8") as f:
            json.dump(index, f, ensure_ascii=False, indent=2)

        ret = {
            "flattened": flattened,
            "merged": merged,
            "paths": {
                "flattened": flattened_path,
                "merged": merged_path,
                "index": index_path
            },
            "index": index
        }
        return ret

if __name__ == "__main__":
    import sys
    if len(sys.argv) < 3:
        print("Usage: python docx_to_json.py <input.docx> <out_dir> [--debug]")
        raise SystemExit(1)
    debug = ("--debug" in sys.argv)
    docx = sys.argv[1]
    out_dir = sys.argv[2]
    result = convert_docx_to_json(docx, out_dir, debug=debug)
    print(json.dumps({"ok": True, "paths": result["paths"]}, ensure_ascii=False, indent=2))
