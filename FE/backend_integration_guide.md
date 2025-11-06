# 로컬 환경 OnlyOffice 연동 가이드 (for Backend)

이 문서는 프론트엔드(Next.js)와 백엔드(FastAPI)가 로컬 환경에서 파일을 주고받고, OnlyOffice Document Server를 통해 문서를 편집하는 전체 과정을 설명합니다.

## 🚀 전체 연동 플로우 (End-to-End)

아래는 파일 업로드부터 편집, 최종 저장까지 이어지는 전체 데이터 흐름입니다.

### 📄 1단계: 문서 로딩 (Loading)

1.  **[FE] 파일 선택**: 사용자가 `DraftingPanel`에서 파일을 선택합니다.
2.  **[FE→BE] 업로드 요청**: `fetch` API를 통해 백엔드 `/upload` 엔드포인트로 `FormData`가 전송됩니다.
3.  **[BE] 파일 저장 및 정보 반환**: FastAPI 서버는 파일을 `uploads/` 폴더에 **UUID 파일명**으로 저장하고, 접근 가능한 **`fileUrl`**과 고유 **`key`**를 반환합니다.
4.  **[FE] 상태 업데이트**: 프론트엔드는 응답받은 파일 정보(`fileUrl`, `key` 등)를 **Zustand 스토어**에 저장하고, 화면을 에디터 모드로 전환합니다.
5.  **[FE→BE] JWT 토큰 요청**: `EditorPanel` 컴포넌트는 문서 정보를 담은 `config` 객체를 생성하여, 백엔드 `/generate-token` 엔드포인트로 **JWT 토큰**을 요청합니다.
6.  **[BE] 토큰 생성 및 반환**: FastAPI 서버는 `config` 내용을 Payload에 담아 **JWT를 서명**하고 프론트엔드로 반환합니다.
7.  **[FE] 에디터 렌더링**: 프론트엔드는 최종 `config` (토큰 포함)를 `<DocumentEditor>` 컴포넌트에 전달하여 OnlyOffice 에디터를 화면에 렌더링합니다.

### 💾 2단계: 문서 저장 (Saving)

8.  **[User] 편집 및 저장**: 사용자가 에디터 내에서 문서를 수정한 후 저장 버튼을 누릅니다.
9.  **[OnlyOffice→FE] Callback 호출**: OnlyOffice 서버는 `config`에 명시된 `callbackUrl`(예: `.../api/onlyoffice/callback`)로 `POST` 요청을 보냅니다. 이 요청의 Body에는 **최종 저장된 파일의 임시 다운로드 URL**과 문서 `key`가 포함됩니다 (`status: 2`).
10. **[FE] 최신 파일 다운로드 및 저장**: Next.js의 **API Route** 핸들러가 콜백 요청을 받아, 임시 URL에서 최신 버전의 파일을 다운로드합니다.
11. **[FE] → [BE] 파일 덮어쓰기**: 다운로드한 파일 버퍼(Buffer)를 백엔드 서버의 `uploads/` 폴더에 있는 원본 파일 위에 **덮어쓰기(overwrite)**하여 최종 저장을 완료합니다.

---

## 1. 파일 업로드 (FE -> BE)

### 프론트엔드 (`src/components/DraftingPanel.tsx`)

사용자가 파일을 선택하면 `uploadFileToServer` 함수가 실행됩니다. 이 함수는 `fetch`를 사용해 백엔드로 파일을 보냅니다.

```typescript
// src/components/DraftingPanel.tsx

const uploadFileToServer = async (file: File) => {
  if (!file) return;

  const formData = new FormData();
  formData.append('file', file);

  try {
    console.log("Uploading file to backend...");
    // 백엔드 8001 포트의 /upload 엔드포인트 호출
    const response = await fetch('http://localhost:8001/upload', {
      method: 'POST',
      body: formData,
    });

    if (!response.ok) {
      throw new Error('File upload failed.');
    }

    const result = await response.json();
    console.log("✅ File uploaded successfully. Response:", result);
    
    // 성공 시, 스토어에 파일 정보를 저장하고 화면 전환
    setUploadedFileInfo(result);

  } catch (error) {
    console.error("❌ Error uploading file:", error);
  }
};
```

### 백엔드 (`backend/main.py`)

`/upload` 엔드포인트는 `UploadFile`을 받아 서버 내부에 저장하고, OnlyOffice가 접근할 수 있는 정보들을 반환합니다.

**주요 로직:**
-   **안전한 파일명**: 한글 등 비 ASCII 문자로 인한 오류를 막기 위해, 수신된 파일은 `uuid` 기반의 새 이름(예: `a1b2c3d4.docx`)으로 `uploads/` 폴더에 저장됩니다.
-   **`fileUrl`**: OnlyOffice 컨테이너가 FastAPI 서버의 정적 파일에 접근할 수 있도록 `host.docker.internal` 주소를 사용합니다.
-   **`key`**: OnlyOffice가 문서의 버전을 관리하는 고유 키입니다.
-   **`title`**: 에디터 상단에 표시될 제목으로, 원본 파일명을 사용합니다.

```python
# backend/main.py

UPLOAD_DIRECTORY = os.path.join(os.path.dirname(__file__), "uploads")
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIRECTORY), name="uploads")

@app.post("/upload", response_model=UploadResponse)
async def upload_file(file: UploadFile = File(...)):
    # --- UUID 기반의 안전한 파일명 생성 ---
    original_filename = file.filename
    file_extension = original_filename.split('.')[-1].lower()
    safe_filename = f"{uuid.uuid4()}.{file_extension}"
    
    file_path = os.path.join(UPLOAD_DIRECTORY, safe_filename)
    
    # 파일 저장
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    
    # OnlyOffice 컨테이너가 접근할 URL
    file_url = f"http://host.docker.internal:8001/uploads/{safe_filename}"
    
    # OnlyOffice가 사용할 고유 키
    file_key = f"{safe_filename}_{datetime.now().timestamp()}"
    
    return {
        "fileUrl": file_url,
        "key": file_key,
        "title": original_filename,
    }
```

---

## 2. OnlyOffice 뷰어 초기화 (JWT 토큰)

### 프론트엔드 (`src/components/EditorPanel.tsx`)

파일 정보가 준비되면, `useEffect` 훅이 실행되어 백엔드에 JWT 토큰을 요청하고, 받은 토큰을 포함한 최종 `config`를 `<DocumentEditor>` 컴포넌트에 전달합니다.

```typescript
// src/components/EditorPanel.tsx

useEffect(() => {
  const initializeEditorConfig = async () => {
    if (fileUrl && uploadedFileName && documentKey && isScriptLoaded) {
      // 1. 기본 설정 객체 생성
      const baseConfig = {
        document: {
          fileType: /* ... */,
          key: documentKey,
          title: uploadedFileName,
          url: fileUrl,
        },
        documentType: 'word',
        editorConfig: {
          mode: 'edit',
          callbackUrl: 'http://host.docker.internal:3000/api/onlyoffice/callback',
          user: { id: 'user-1', name: 'Gemini User' },
        },
      };

      try {
        // 2. 백엔드에 토큰 요청
        const tokenResponse = await fetch('http://localhost:8001/generate-token', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(baseConfig),
        });

        const { token } = await tokenResponse.json();

        // 3. 최종 config 상태 업데이트 -> DocumentEditor 렌더링
        setConfig({ ...baseConfig, token });
      } catch (error) { /* ... */ }
    }
  };
  initializeEditorConfig();
}, [/* ... */]);

// ... JSX ...
return (
  // ...
  <DocumentEditor
    id="onlyoffice-editor"
    documentServerUrl="http://localhost:8080"
    config={config}
    onReady={handleReady}
  />
  // ...
)
```

### 백엔드 (`backend/main.py`)

`/generate-token` 엔드포인트는 프론트엔드에서 받은 `config`를 payload에 담아 JWT 토큰을 생성합니다. 이 토큰은 OnlyOffice 서버가 문서 정보가 위변조되지 않았음을 검증하는 데 사용됩니다.

```python
# backend/main.py

JWT_SECRET = "my-secret-key" # Docker 컨테이너의 JWT_SECRET과 동일해야 함

@app.post("/generate-token", response_model=TokenResponse)
def generate_token(config: DocumentConfig):
    payload = {
        "document": config.document,
        "editorConfig": config.editorConfig,
    }
    # 토큰 만료 시간 설정
    payload["exp"] = datetime.now(timezone.utc) + timedelta(minutes=5)
    
    # JWT 토큰 생성
    encoded_token = jwt.encode(payload, JWT_SECRET, algorithm="HS256")
    
    return {"token": encoded_token}
```

---

## 3. 문서 저장 (Callback)

### 프론트엔드 (`src/app/api/onlyoffice/callback/route.ts`)

사용자가 편집기에서 문서를 저장하면, OnlyOffice 서버는 `editorConfig.callbackUrl`로 `POST` 요청을 보냅니다. Next.js에서는 이 요청을 API Route가 처리합니다.

**주요 로직:**
-   `body.status === 2`: 문서가 성공적으로 편집되고 저장되었음을 의미합니다.
-   `body.url`: OnlyOffice 서버에 임시 저장된 **최신 버전의 문서**를 다운로드할 수 있는 URL입니다.
-   `body.key`: 문서의 고유 키.
-   `fetch`를 사용해 최신 버전 문서를 다운로드하고, `fs.writeFile`을 사용해 백엔드의 `uploads/` 폴더에 덮어씁니다.

```typescript
// src/app/api/onlyoffice/callback/route.ts

export async function POST(request: NextRequest) {
  try {
    const body = await request.json();

    // status 2: 문서 편집 후 저장 완료
    if (body.status === 2) {
      const fileUrl = body.url;
      const fileName = body.key.split('_')[0]; // key에서 원본 파일명 추출
      
      // 1. OnlyOffice 서버에서 최신 파일 다운로드
      const downloadResponse = await fetch(fileUrl);
      const fileBuffer = Buffer.from(await downloadResponse.arrayBuffer());

      // 2. 백엔드 uploads 폴더에 파일 저장 (덮어쓰기)
      const savePath = path.join(process.cwd(), 'backend', 'uploads', fileName);
      await fs.writeFile(savePath, fileBuffer);
    }

    // OnlyOffice 서버에 성공 응답
    return NextResponse.json({ error: 0 });

  } catch (error) {
    // ...
  }
}
```

---

## 4. 커스텀 폰트 적용

### ⚠️ 중요: 폰트 저작권 및 파일 형식 주의사항

- **저작권 확인**: **맑은 고딕, 신명조** 등 운영체제에 기본으로 포함된 폰트들은 대부분 재배포가 허용되지 않습니다. 서버에 폰트를 포함하여 서비스하는 것은 재배포에 해당하므로, 저작권 문제가 발생할 수 있습니다. 반드시 **상업적 이용 및 재배포가 가능한 라이선스**의 폰트(예: Noto Sans KR, 나눔고딕 등)를 사용해야 합니다.
- **파일 형식**: OnlyOffice 서버에 적용하려면 `.ttf` 또는 `.otf` 형식의 폰트 파일이 필요합니다.

### Docker 실행 명령어

로컬의 폰트 폴더를 Docker 컨테이너 내부의 폰트 경로로 마운트하여 커스텀 폰트를 적용합니다.

1.  **Docker 컨테이너 실행**:
    `-v` 옵션을 사용하여 로컬의 `my-fonts` 폴더를 컨테이너의 `/usr/share/fonts/my-fonts`로 연결합니다.

    ```bash
    docker run -i -t -d -p 8080:80 \
      -v "C:/Users/SSAFY/Desktop/1103_font/S13P31E109/FE/my-fonts":/usr/share/fonts/my-fonts \
      -e JWT_ENABLED=true \
      -e JWT_SECRET=my-secret-key \
      --restart=always onlyoffice/documentserver
    ```
    > **경로 주의**: Windows 환경에서는 `\` 대신 `/`를 사용해야 합니다. 경로는 실제 폰트 폴더 위치에 맞게 수정해주세요.

2.  **폰트 캐시 갱신**:
    컨테이너가 실행된 후, 아래 명령어를 터미널에서 실행하여 OnlyOffice 서버가 새 폰트를 인식하도록 합니다.

    ```bash
    # 1. 'docker ps'로 컨테이너 ID 확인
    docker ps

    # 2. 아래 명령어 실행 (ID 교체)
    docker exec <container_id> documentserver-generate-allfonts.sh
    ```

### 새 폰트 추가 시

1.  로컬 `my-fonts` 폴더에 새 폰트 파일(.ttf, .otf)을 추가합니다.
2.  위의 `docker exec ... documentserver-generate-allfonts.sh` 명령어를 다시 실행하여 캐시를 갱신합니다.
3.  웹 브라우저에서 편집기 페이지를 강력 새로고침(`Ctrl+Shift+R`)하여 변경 사항을 확인합니다.
