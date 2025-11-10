// public/ai-plugin/plugin.js
(function() {

    // 1. window.onload 이벤트로 API 주입을 기다립니다.
    window.onload = function() {

        // 2. window.Asc (parent 아님)가 존재하는지 확인합니다.
        if (window.Asc && window.Asc.plugin) {

            // 3. API가 존재하면 플러그인 함수들을 정의합니다.
            window.Asc.plugin.init = function() {

                // '선택 범위에서 바꾸기' 버튼 클릭 시
                document.getElementById("replace_button").onclick = function() {
                    const searchText = document.getElementById("search_text").value;
                    const replaceText = document.getElementById("replace_text").value;
                    
                    if (!searchText) {
                        alert("찾을 내용을 입력하세요.");
                        return;
                    }

                    window.Asc.plugin.executeMethod("SearchAndReplace", [[{
                        "searchString": searchText,
                        "replaceString": replaceText,
                        "matchCase": false,
                        "searchInSelection": true 
                    }]]);
                };
                
                // '문서 전체에서 바꾸기' 버튼 클릭 시
                document.getElementById("replace_all_button").onclick = function() {
                    const searchText = document.getElementById("search_text").value;
                    const replaceText = document.getElementById("replace_text").value;

                    if (!searchText) {
                        alert("찾을 내용을 입력하세요.");
                        return;
                    }
                    
                    window.Asc.plugin.executeMethod("SearchAndReplace", [[{
                        "searchString": searchText,
                        "replaceString": replaceText,
                        "matchCase": false,
                        "searchInSelection": false
                    }]]);
                };
            }; // init 함수 정의 끝
            
            window.Asc.plugin.onExternalMouseUp = function() {
            };
            
            window.Asc.plugin.button = function(id) {
                this.executeCommand("close", "");
            };

        } else {
            console.error("OnlyOffice API (window.Asc) not found.");
        }
    }; // window.onload 끝
})(); // 즉시 실행 함수 끝
