package app.docedit.auth;

import java.time.Duration;
import java.time.Instant;

import app.docedit.config.AppProperties;
import com.auth0.jwt.JWT;
import com.auth0.jwt.algorithms.Algorithm;
import com.auth0.jwt.exceptions.JWTVerificationException;
import com.auth0.jwt.exceptions.TokenExpiredException;
import com.auth0.jwt.interfaces.DecodedJWT;
import org.springframework.stereotype.Component;

@Component
public class JwtService {

    public record AccessClaims(long userId, long deviceId, int authVersion, boolean expired) {}
    public record PendingClaims(long userId, boolean remember) {}

    private static final Duration PENDING_TTL = Duration.ofMinutes(5);
    private static final long LENIENT_LEEWAY_SECONDS = 60L * 60 * 24 * 365;

    private final Algorithm alg;
    private final AppProperties props;

    public JwtService(AppProperties props) {
        if (props.secretKey() == null || props.secretKey().length() < 32) {
            throw new IllegalStateException("APP_SECRET_KEY must be at least 32 characters. Generate one with --cmd=generate-key");
        }
        this.props = props;
        this.alg = Algorithm.HMAC256(props.secretKey());
    }

    public String issueAccess(long userId, long deviceId, int authVersion) {
        Instant now = Instant.now();
        return JWT.create()
                .withSubject(String.valueOf(userId))
                .withClaim("typ", "access")
                .withClaim("did", deviceId)
                .withClaim("av", authVersion)
                .withIssuedAt(now)
                .withExpiresAt(now.plus(Duration.ofMinutes(props.accessTtlMinutes())))
                .sign(alg);
    }

    /**
     * Verifies signature and type. An expired-but-otherwise-valid token is returned with expired=true so the
     * caller can still check the device row and answer token_expired (silent refresh) instead of logging out.
     */
    public AccessClaims verifyAccess(String token) {
        DecodedJWT jwt;
        boolean expired = false;
        try {
            jwt = JWT.require(alg).withClaim("typ", "access").build().verify(token);
        } catch (TokenExpiredException e) {
            jwt = JWT.require(alg).withClaim("typ", "access").acceptExpiresAt(LENIENT_LEEWAY_SECONDS).build().verify(token);
            expired = true;
        }
        return new AccessClaims(Long.parseLong(jwt.getSubject()), jwt.getClaim("did").asLong(),
                jwt.getClaim("av").asInt(), expired);
    }

    public String issuePending(long userId, boolean remember) {
        Instant now = Instant.now();
        return JWT.create()
                .withSubject(String.valueOf(userId))
                .withClaim("typ", "2fa")
                .withClaim("rem", remember)
                .withIssuedAt(now)
                .withExpiresAt(now.plus(PENDING_TTL))
                .sign(alg);
    }

    /** @throws JWTVerificationException when invalid or expired */
    public PendingClaims verifyPending(String token) {
        DecodedJWT jwt = JWT.require(alg).withClaim("typ", "2fa").build().verify(token);
        return new PendingClaims(Long.parseLong(jwt.getSubject()), jwt.getClaim("rem").asBoolean());
    }
}
