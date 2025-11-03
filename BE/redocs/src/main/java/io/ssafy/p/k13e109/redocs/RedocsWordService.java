package io.ssafy.p.k13e109.redocs;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.docx4j.fonts.IdentityPlusMapper;
import org.docx4j.fonts.Mapper;
import org.docx4j.fonts.PhysicalFonts;
import org.docx4j.openpackaging.packages.WordprocessingMLPackage;
import org.docx4j.wml.*;
import org.springframework.stereotype.Service;

import java.io.ByteArrayOutputStream;
import java.math.BigInteger;

@Service
public class RedocsWordService {

    private static final ObjectMapper MAPPER = new ObjectMapper();
    private static final ObjectFactory W = new ObjectFactory();

    /** JSON → DOCX */
    public byte[] renderDocx(byte[] jsonBytes) throws Exception {
        // 디버그용 배너 (로그에서 이 줄이 보여야 이 클래스가 실제로 쓰이는 것)
        System.out.println("[RedocsWordService] renderDocx() v2 - applying eastAsia fonts");

        JsonNode root = MAPPER.readTree(jsonBytes);
        JsonNode doc = root.get("document");
        WordprocessingMLPackage pkg = WordprocessingMLPackage.createPackage();

        // 1) 폰트 매퍼: 한글/영문 내부명 모두 매핑
        configureFontMapper(pkg);

        // 2) 문서 기본 폰트(docDefaults)도 선제 설정(동아시아 포함)
        setDocumentDefaultFont(pkg, "Malgun Gothic");

        // 3) 콘텐츠 렌더링
        if (doc != null && doc.has("sections")) {
            for (JsonNode section : doc.get("sections")) {
                JsonNode content = section.get("content");
                if (content == null) continue;
                for (JsonNode block : content) {
                    renderBlock(pkg, block);
                }
            }
        }

        ByteArrayOutputStream out = new ByteArrayOutputStream();
        pkg.save(out);
        return out.toByteArray();
    }

    /** 폰트 매퍼 설정 */
    private void configureFontMapper(WordprocessingMLPackage pkg) throws Exception {
        PhysicalFonts.discoverPhysicalFonts();
        Mapper mapper = new IdentityPlusMapper();

        // 윈도우 기본
        if (PhysicalFonts.get("Malgun Gothic") != null) {
            mapper.put("Malgun Gothic", PhysicalFonts.get("Malgun Gothic"));
            mapper.put("맑은 고딕",     PhysicalFonts.get("Malgun Gothic"));
        }
        // 나눔고딕 (설치돼 있어야 적용)
        if (PhysicalFonts.get("NanumGothic") != null) {
            mapper.put("NanumGothic",  PhysicalFonts.get("NanumGothic"));
            mapper.put("나눔고딕",        PhysicalFonts.get("NanumGothic"));
        }
        // 굴림
        if (PhysicalFonts.get("Gulim") != null) {
            mapper.put("Gulim",        PhysicalFonts.get("Gulim"));
            mapper.put("굴림",           PhysicalFonts.get("Gulim"));
            mapper.put("굴림체",          PhysicalFonts.get("Gulim"));
        }

        pkg.setFontMapper(mapper);
    }

    /** 문서 기본 rPr(스타일: docDefaults)에 폰트 깔기 */
    private void setDocumentDefaultFont(WordprocessingMLPackage pkg, String fontName) {
        // styles part 생성/획득
        org.docx4j.openpackaging.parts.WordprocessingML.MainDocumentPart mdp = pkg.getMainDocumentPart();
        org.docx4j.openpackaging.parts.WordprocessingML.StyleDefinitionsPart stylesPart =
                mdp.getStyleDefinitionsPart(true);

        Styles styles = stylesPart.getJaxbElement();
        if (styles.getDocDefaults() == null) {
            styles.setDocDefaults(W.createDocDefaults());
        }
        DocDefaults dd = styles.getDocDefaults();

        // 기본 런 속성
        CTDefaultRunProperties rprDef = dd.getRPrDefault();
        if (rprDef == null) {
            rprDef = W.createCTDefaultRunProperties();
            dd.setRPrDefault(rprDef);
        }
        RPr rPr = rprDef.getRPr();
        if (rPr == null) {
            rPr = W.createRPr();
            rprDef.setRPr(rPr);
        }
        RFonts rFonts = rPr.getRFonts();
        if (rFonts == null) {
            rFonts = W.createRFonts();
            rPr.setRFonts(rFonts);
        }
        rFonts.setAscii(fontName);
        rFonts.setHAnsi(fontName);
        rFonts.setCs(fontName);
        rFonts.setEastAsia(fontName);

        // 기본 폰트 크기도 11pt로 깔아둠 (필요시 JSON에서 개별 덮어쓰기)
        HpsMeasure sz = W.createHpsMeasure();
        sz.setVal(BigInteger.valueOf(22)); // 11pt
        rPr.setSz(sz);
        rPr.setSzCs(sz);
    }

    /** 블록 렌더링 */
    private void renderBlock(WordprocessingMLPackage pkg, JsonNode block) {
        String type = block.get("type").asText();

        switch (type) {
            case "heading": {
                P p = createParagraph(
                        block.get("text").asText(),
                        getFont(block),
                        getFontSize(block),
                        block.has("bold") && block.get("bold").asBoolean()
                );
                pkg.getMainDocumentPart().addObject(p);
                break;
            }

            case "paragraph": {
                if (block.has("runs")) {
                    P p = createParagraphWithRuns(block);
                    pkg.getMainDocumentPart().addObject(p);
                } else {
                    P p = createParagraph(
                            block.get("text").asText(),
                            getFont(block),
                            getFontSize(block),
                            block.has("bold") && block.get("bold").asBoolean()
                    );
                    pkg.getMainDocumentPart().addObject(p);
                }
                break;
            }

            case "bulletList": {
                // 단순 문단들로 표현 (목록 번호 붙이기 전 최소 구현)
                for (JsonNode item : block.get("items")) {
                    String txt = "• " + item.get("text").asText();
                    P p = createParagraph(txt, getFont(block), getFontSize(block), false);
                    pkg.getMainDocumentPart().addObject(p);
                }
                break;
            }

            case "numberedList": {
                int i = 1;
                for (JsonNode item : block.get("items")) {
                    String txt = (i++) + ". " + item.get("text").asText();
                    P p = createParagraph(txt, getFont(block), getFontSize(block), false);
                    pkg.getMainDocumentPart().addObject(p);
                }
                break;
            }

            case "pageBreak": {
                pkg.getMainDocumentPart().addObject(createPageBreak());
                break;
            }

            case "table": {
                // 최소 테이블 생성 (글꼴은 행/셀의 첫 런에 적용)
                Tbl tbl = W.createTbl();
                // 헤더 행
                Tr trHead = W.createTr();
                for (JsonNode col : block.get("columns")) {
                    Tc tc = W.createTc();
                    String header = col.get("header").asText();
                    String font = col.has("font") ? col.get("font").asText() : getFont(block);
                    int size = col.has("fontSize") ? col.get("fontSize").asInt() : getFontSize(block);
                    P p = createParagraph(header, font, size, true);
                    tc.getContent().add(p);
                    trHead.getContent().add(tc);
                }
                tbl.getContent().add(trHead);

                // 데이터 행
                for (JsonNode row : block.get("rows")) {
                    Tr tr = W.createTr();
                    for (JsonNode col : block.get("columns")) {
                        String key = col.get("key").asText();
                        Tc tc = W.createTc();
                        String txt = row.get(key).asText();
                        String font = col.has("font") ? col.get("font").asText() : getFont(block);
                        int size = col.has("fontSize") ? col.get("fontSize").asInt() : getFontSize(block);
                        P p = createParagraph(txt, font, size, false);
                        tc.getContent().add(p);
                        tr.getContent().add(tc);
                    }
                    tbl.getContent().add(tr);
                }
                pkg.getMainDocumentPart().addObject(tbl);

                // 캡션 (옵션)
                if (block.has("caption")) {
                    P cap = createParagraph(block.get("caption").get("text").asText(),
                            getFont(block), getFontSize(block), false);
                    pkg.getMainDocumentPart().addObject(cap);
                }
                break;
            }

            default:
                // 미지원 타입 무시
        }
    }

    /** 단일 문단 생성 */
    private P createParagraph(String text, String font, int fontSize, boolean bold) {
        P p = W.createP();
        // 문단 기본 폰트(동아시아 포함)
        applyFontToParagraph(p, font);

        R r = W.createR();
        Text t = W.createText();
        t.setValue(text);
        r.getContent().add(t);
        // 런 폰트/크기/볼드
        applyFontToRun(r, font, fontSize, bold);

        p.getContent().add(r);
        return p;
    }

    /** runs 포함 문단 */
    private P createParagraphWithRuns(JsonNode block) {
        String font = getFont(block);
        int size = getFontSize(block);

        P p = W.createP();
        applyFontToParagraph(p, font);

        for (JsonNode rnode : block.get("runs")) {
            R r = W.createR();
            Text t = W.createText();
            t.setValue(rnode.get("text").asText());
            r.getContent().add(t);

            boolean bold = rnode.has("bold") && rnode.get("bold").asBoolean();
            applyFontToRun(r, font, size, bold);

            p.getContent().add(r);
        }
        return p;
    }

    /** 페이지 나눔 */
    private P createPageBreak() {
        P p = W.createP();
        R r = W.createR();
        Br br = W.createBr();
        br.setType(STBrType.PAGE);
        r.getContent().add(br);
        p.getContent().add(r);
        return p;
    }

    /** 런에 폰트/크기/볼드 적용 (eastAsia 포함) */
    private void applyFontToRun(R run, String font, int fontSize, boolean bold) {
        RPr rpr = run.getRPr();
        if (rpr == null) {
            rpr = W.createRPr();
            run.setRPr(rpr);
        }
        RFonts rFonts = rpr.getRFonts();
        if (rFonts == null) {
            rFonts = W.createRFonts();
            rpr.setRFonts(rFonts);
        }
        rFonts.setAscii(font);
        rFonts.setHAnsi(font);
        rFonts.setCs(font);
        rFonts.setEastAsia(font);

        if (bold) rpr.setB(W.createBooleanDefaultTrue());

        HpsMeasure sz = W.createHpsMeasure();
        sz.setVal(BigInteger.valueOf(fontSize * 2)); // half-point
        rpr.setSz(sz);
        rpr.setSzCs(sz);
    }

    /** 문단 기본 rPr에 폰트 적용 (eastAsia 포함) */
    private void applyFontToParagraph(P p, String font) {
        PPr ppr = p.getPPr();
        if (ppr == null) {
            ppr = W.createPPr();
            p.setPPr(ppr);
        }
        ParaRPr paraRPr = ppr.getRPr();
        if (paraRPr == null) {
            paraRPr = W.createParaRPr();
            ppr.setRPr(paraRPr);
        }
        RFonts rFonts = paraRPr.getRFonts();
        if (rFonts == null) {
            rFonts = W.createRFonts();
            paraRPr.setRFonts(rFonts);
        }
        rFonts.setAscii(font);
        rFonts.setHAnsi(font);
        rFonts.setCs(font);
        rFonts.setEastAsia(font);
    }

    /** JSON helpers */
    private String getFont(JsonNode node) {
        // JSON은 한글명/영문명 둘 다 허용 (매퍼가 둘 다 커버)
        return node.has("font") ? node.get("font").asText() : "맑은 고딕";
    }

    private int getFontSize(JsonNode node) {
        return node.has("fontSize") ? node.get("fontSize").asInt() : 11;
    }
}
