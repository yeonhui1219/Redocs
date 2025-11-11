(function() {

    let attempts = 0;
    const maxAttempts = 50; // 50 * 100ms = 5 seconds
    const interval = 100;

    function initializePluginLogic() {
        console.log("window.Asc and window.Asc.plugin are defined.");

        window.Asc.plugin.init = function() {
            console.log("window.Asc.plugin.init called.");
            var plugin = this;

            // ================== Helper Function ==================
            const getSelectedRange = function(oDocument) {
                console.log("getSelectedRange called.");
                let oRange = oDocument.GetSelection();
                if (!oRange || "" === oRange.GetText()) {
                    console.log("No selection, selecting current word.");
                    oDocument.SelectCurrentWord();
                    oRange = oDocument.GetSelection();
                }
                if (oRange) {
                    console.log("Selected text range obtained.");
                    console.log("Selected text:", oRange.GetText());
                } else {
                    console.log("Failed to get selected text range.");
                }
                return oRange;
            };

            // ================== Text Replacement ==================
            document.getElementById("replace_selection_button").onclick = function() {
                console.log("Replace selection button clicked.");
                const replaceText = document.getElementById("replace_text").value;
                console.log("Replace text:", replaceText);

                plugin.callCommand(function() {
                    console.log("callCommand callback for replace selection.");
                    var oDocument = Api.GetDocument();
                    var oRange = getSelectedRange(oDocument);
                    if (oRange) {
                        oRange.SetText(replaceText);
                        console.log("Text replaced in selection.");
                    }
                }, true);
            };

            // ================== Text Style Modification ==================
            document.getElementById("bold_button").onclick = function() {
                console.log("Bold button clicked.");
                plugin.callCommand(function() {
                    console.log("callCommand callback for bold.");
                    var oDocument = Api.GetDocument();
                    var oRange = getSelectedRange(oDocument);
                    if (oRange) {
                        var oTextPr = oRange.GetTextPr();
                        oRange.SetBold(!oTextPr.b);
                        console.log("Bold toggled.");
                    }
                }, true);
            };

            document.getElementById("italic_button").onclick = function() {
                console.log("Italic button clicked.");
                plugin.callCommand(function() {
                    console.log("callCommand callback for italic.");
                    var oDocument = Api.GetDocument();
                    var oRange = getSelectedRange(oDocument);
                    if (oRange) {
                        var oTextPr = oRange.GetTextPr();
                        oRange.SetItalic(!oTextPr.i);
                        console.log("Italic toggled.");
                    }
                }, true);
            };

            document.getElementById("underline_button").onclick = function() {
                console.log("Underline button clicked.");
                plugin.callCommand(function() {
                    console.log("callCommand callback for underline.");
                    var oDocument = Api.GetDocument();
                    var oRange = getSelectedRange(oDocument);
                    if (oRange) {
                        var oTextPr = oRange.GetTextPr();
                        oRange.SetUnderline(!oTextPr.u);
                        console.log("Underline toggled.");
                    }
                }, true);
            };

            document.getElementById("strikeout_button").onclick = function() {
                console.log("Strikeout button clicked.");
                plugin.callCommand(function() {
                    console.log("callCommand callback for strikeout.");
                    var oDocument = Api.GetDocument();
                    var oRange = getSelectedRange(oDocument);
                    if (oRange) {
                        var oTextPr = oRange.GetTextPr();
                        oRange.SetStrikeout(!oTextPr.s);
                        console.log("Strikeout toggled.");
                    }
                }, true);
            };

            document.getElementById("increase_font_size_button").onclick = function() {
                console.log("Increase font size button clicked.");
                plugin.callCommand(function() {
                    console.log("callCommand callback for increase font size.");
                    var oDocument = Api.GetDocument();
                    var oRange = getSelectedRange(oDocument);
                    if (oRange) {
                        var oTextPr = oRange.GetTextPr();
                        var currentSize = oTextPr.sz;
                        oRange.SetFontSize(currentSize + 2);
                        console.log("Font size increased to:", currentSize + 2);
                    }
                }, true);
            };

            document.getElementById("decrease_font_size_button").onclick = function() {
                console.log("Decrease font size button clicked.");
                plugin.callCommand(function() {
                    console.log("callCommand callback for decrease font size.");
                    var oDocument = Api.GetDocument();
                    var oRange = getSelectedRange(oDocument);
                    if (oRange) {
                        var oTextPr = oRange.GetTextPr();
                        var currentSize = oTextPr.sz;
                        if (currentSize > 2) {
                            oRange.SetFontSize(currentSize - 2);
                            console.log("Font size decreased to:", currentSize - 2);
                        } else {
                            console.log("Font size already at minimum.");
                        }
                    }
                }, true);
            };
        };

        window.Asc.plugin.button = function(id) {
            console.log("Asc.plugin.button called with ID:", id);
            this.executeCommand("close", "");
        };

        window.Asc.plugin.onExternalMouseUp = function() {
            console.log("Asc.plugin.onExternalMouseUp called.");
        };
    }

    function checkApiReady() {
        console.log("Plugin script started. Attempt:", attempts + 1);
        if (window.Asc && window.Asc.plugin) {
            initializePluginLogic();
        } else if (attempts < maxAttempts) {
            attempts++;
            setTimeout(checkApiReady, interval);
        } else {
            console.error("Plugin script: window.Asc or window.Asc.plugin is undefined after", maxAttempts * interval, "ms.");
        }
    }

    checkApiReady();

})();