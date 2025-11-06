package io.ssafy.p.k13e109.redocs.common;

public class ApiException extends RuntimeException {
    private final ErrorCodes code;

    public ApiException(ErrorCodes code) {
        super(code.getMessage());
        this.code = code;
    }

    public ApiException(ErrorCodes code, String detail) {
        super(code.getMessage() + (detail != null ? " :: " + detail : ""));
        this.code = code;
    }

    public ErrorCodes getCode() {
        return code;
    }
}
