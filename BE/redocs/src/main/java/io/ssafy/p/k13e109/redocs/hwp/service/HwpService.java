package io.ssafy.p.k13e109.redocs.hwp.service;

import kr.dogfoot.hwplib.object.HWPFile;
import kr.dogfoot.hwplib.object.bodytext.BodyText;
import kr.dogfoot.hwplib.object.bodytext.Section;
import kr.dogfoot.hwplib.object.bodytext.paragraph.Paragraph;
import kr.dogfoot.hwplib.object.bodytext.paragraph.charshape.ParaCharShape;
import kr.dogfoot.hwplib.object.bodytext.paragraph.lineseg.LineSegItem;
import kr.dogfoot.hwplib.object.bodytext.paragraph.lineseg.ParaLineSeg;
import kr.dogfoot.hwplib.tool.blankfilemaker.BlankFileMaker;
import kr.dogfoot.hwplib.writer.HWPWriter;
import org.springframework.stereotype.Service;

import java.io.ByteArrayOutputStream;

@Service
public class HwpService {

    public byte[] createHwp(String title, String body) throws Exception {
        // 1) 빈 문서
        HWPFile hwpFile = BlankFileMaker.make();

        BodyText bodyText = hwpFile.getBodyText();
        Section section  = bodyText.getSectionList().get(0);

        // 2) 제목: 기본(0번) 문단 사용
        Paragraph p0 = section.getParagraph(0);
        if (p0.getText() == null) p0.createText();
        p0.getHeader().setParaShapeId(0);      // 기본 문단 서식
        p0.getText().addString(title);
        // 라인세그/문자모양 기본값을 명시적으로 만들어 둠
        makeLineSegIfAbsent(p0);
        makeParaCharShapeIfAbsent(p0);

        // 3) 본문: 새 문단 추가
        Paragraph p1 = section.addNewParagraph();   // 헤더는 자동 생성됨
        if (p1.getText() == null) p1.createText();
        p1.getHeader().setParaShapeId(0);
        p1.getText().addString(body);
        makeLineSegIfAbsent(p1);
        makeParaCharShapeIfAbsent(p1);

        // 4) 저장
        ByteArrayOutputStream baos = new ByteArrayOutputStream();
        HWPWriter.toStream(hwpFile, baos);
        return baos.toByteArray();
    }

    /** 최소 1개의 LineSegItem을 보장 (메서드 이름 오타/카운트 사용 안 함) */
    private void makeLineSegIfAbsent(Paragraph p) {
        if (p.getLineSeg() == null) p.createLineSeg();
        ParaLineSeg pls = p.getLineSeg();
        // 바로 하나 추가(카운트 체크 없이)
        if (pls != null) {
            LineSegItem lsi = pls.addNewLineSegItem();
            // 메서드명은 setTextStartPosition (Position 철자 주의)
            lsi.setTextStartPosition(0);
            lsi.setLineVerticalPosition(0);
            lsi.setLineHeight(1100);                 // ≒ 11pt
            lsi.setTextPartHeight(1100);
            lsi.setDistanceBaseLineToLineVerticalPosition(935); // ≒ 11pt*0.85
            lsi.setLineSpace(400);                   // ≒ 4pt
            lsi.setStartPositionFromColumn(0);
            lsi.setSegmentWidth(10000);
            lsi.getTag().setFirstSegmentAtLine(true);
            lsi.getTag().setLastSegmentAtLine(true);
        }
    }

    /** ParaCharShape 기본 매핑을 보장 (카운트 메서드 없이 바로 추가) */
    private void makeParaCharShapeIfAbsent(Paragraph p) {
        if (p.getCharShape() == null) p.createCharShape();
        ParaCharShape pcs = p.getCharShape();
        // 문단 전체에 DocInfo의 0번 CharShape를 적용
        if (pcs != null) {
            pcs.addParaCharShape(0, 0); // (문자 시작 위치 0, CharShape ID 0)
        }
    }
}
