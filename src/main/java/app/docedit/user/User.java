package app.docedit.user;

public record User(
        long id,
        String name,
        String email,
        String passwordHash,
        int authVersion,
        String totpSecret,          // encrypted envelope
        String totpPendingSecret,   // encrypted envelope
        boolean totpEnabled,
        Long totpLastStep) {
}
