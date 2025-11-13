(function(window, undefined) {

    function waitForAscPlugin() {
        if (window.Asc && window.Asc.plugin) {
            console.log("✅ Asc.plugin is ready");

            // 1. 선택 영역이 바뀔 때마다 이 함수가 *자동으로* 호출됩니다.
            window.Asc.plugin.init = function(text) {
                console.log("🟢 플러그인 초기화됨:", text);
                // 'text'는 현재 선택된 텍스트입니다.
                // (이곳에 AI 분석 로직을 넣을 수 있습니다.)

                // 예: 선택된 텍스트를 UI에 표시 (테스트용)
                var searchBox = document.getElementById("search_text");
                if (searchBox) {
                    searchBox.value = text || "";
                }
            };

            // 2. "문서 전체에 적용" 버튼 클릭 시
            document.getElementById("replace_all_button").onclick = function() {
                const searchText = document.getElementById("search_text").value;
                const replaceText = document.getElementById("replace_text").value;

                if (!searchText) {
                    return;
                }

                window.Asc.plugin.executeMethod("SearchAndReplace", [{
                    "searchString": searchText,
                    "replaceString": replaceText,
                    "matchCase": false
                }]);
            };

            // 3. "선택 범위에 적용" 버튼 클릭 시
            document.getElementById("replace_button").onclick = function() {
                const replaceText = document.getElementById("replace_text").value;
                window.Asc.plugin.executeMethod("InsertText", [replaceText, true]);
            };

            // 플러그인 창이 닫힐 때 호출됩니다.
            window.Asc.plugin.button = function() {
                this.executeCommand("close", "");
            };

        } else {
            console.warn("⏳ Asc.plugin not ready, retrying...");
            setTimeout(waitForAscPlugin, 100); // 100ms 간격으로 재시도
        }
    }

    waitForAscPlugin();

})(window, undefined);
