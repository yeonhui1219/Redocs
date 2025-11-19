import { NextRequest, NextResponse } from 'next/server';
import fs from 'fs/promises';
import path from 'path';

/**
 * OnlyOffice 서버로부터 GET 요청을 처리하는 핸들러.
 * 서버가 콜백 URL의 유효성을 확인하기 위해 사용될 수 있습니다.
 */
export async function GET(request: NextRequest) {
  console.log('✅ OnlyOffice Callback Received (GET Request)');
  return NextResponse.json({ error: 0 });
}

// OnlyOffice 문서 편집기에서 문서를 저장할 때 호출되는 콜백 핸들러
export async function POST(request: NextRequest) {
  try {
    const body = await request.json();
    console.log('✅ OnlyOffice Callback Received:', JSON.stringify(body, null, 2));

    // status가 2 또는 6이면 문서가 편집 후 저장 준비가 완료되었음을 의미
    // 2: 편집 후 저장, 6: 강제 저장
    if (body.status === 2 || body.status === 6) {
      const fileUrl = body.url;
      // page.tsx에서 설정한 key (fileName + '_ ' + Date) 에서 파일명 추출
      const fileName = body.key.split('_')[0]; 
      
      if (!fileName) {
        throw new Error("Filename could not be determined from the key.");
      }
      
      // 1. OnlyOffice 서버에서 변경된 파일 다운로드
      const downloadResponse = await fetch(fileUrl);
      if (!downloadResponse.ok) {
        throw new Error(`Failed to download file from OnlyOffice server: ${downloadResponse.statusText}`);
      }
      const fileBuffer = Buffer.from(await downloadResponse.arrayBuffer());

      // 2. 파일을 public_docs 폴더에 저장
      //    주의: 이 경로는 서버 환경에 따라 달라질 수 있습니다.
      //    현재 구조는 프로젝트 루트(S13P31E109)에서 실행한다고 가정합니다.
      const savePath = path.join(process.cwd(), 'backend', 'uploads', fileName);
      
      console.log(`⬇️ Downloading new version of ${fileName} from ${fileUrl}`);
      console.log(`💾 Saving to: ${savePath}`);

      await fs.writeFile(savePath, fileBuffer);

      console.log(`✅ Successfully saved ${fileName}`);
    }

    // OnlyOffice 서버에 성공적으로 처리되었음을 알림
    return NextResponse.json({ error: 0 });

  } catch (error) {
    console.error('❌ Error in OnlyOffice callback handler:', error);
    // 오류가 발생했음을 OnlyOffice 서버에 알림
    return NextResponse.json({ error: 1, message: (error as Error).message });
  }
}
