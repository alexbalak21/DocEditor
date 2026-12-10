package app.docedit.cli;

import app.docedit.auth.AccountService;
import app.docedit.auth.RecoveryCodeRepository;
import app.docedit.user.User;
import app.docedit.user.UserRepository;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.boot.SpringApplication;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.stereotype.Component;

/**
 * java -jar docedit.jar --cmd=create-user --name="Me" --email=me@example.com --password=...
 *                       --cmd=reset-totp --email=me@example.com
 *                       --cmd=hash-password --password=...
 * (generate-key is handled in DocEditApplication.main because it needs no config.)
 */
@Component
public class CliRunner implements ApplicationRunner {

    private final UserRepository users;
    private final AccountService accounts;
    private final RecoveryCodeRepository recovery;
    private final ConfigurableApplicationContext ctx;

    public CliRunner(UserRepository users, AccountService accounts, RecoveryCodeRepository recovery,
                     ConfigurableApplicationContext ctx) {
        this.users = users;
        this.accounts = accounts;
        this.recovery = recovery;
        this.ctx = ctx;
    }

    @Override
    public void run(ApplicationArguments args) {
        if (!args.containsOption("cmd")) return;
        int code = 0;
        try {
            switch (args.getOptionValues("cmd").get(0)) {
                case "create-user" -> {
                    String name = opt(args, "name"), email = opt(args, "email").toLowerCase(), pw = opt(args, "password");
                    if (pw.length() < 10) throw new IllegalArgumentException("password must be at least 10 characters");
                    long id = users.create(name, email, accounts.hashPassword(pw));
                    System.out.println("Created user " + id + " <" + email + ">");
                }
                case "reset-totp" -> {
                    User u = users.findByEmail(opt(args, "email").toLowerCase())
                            .orElseThrow(() -> new IllegalArgumentException("no such user"));
                    users.disableTotp(u.id());
                    recovery.deleteAll(u.id());
                    users.bumpAuthVersion(u.id());     // signs every device out
                    System.out.println("2FA disabled for " + u.email() + "; all sessions revoked.");
                }
                case "hash-password" -> System.out.println(accounts.hashPassword(opt(args, "password")));
                default -> throw new IllegalArgumentException("unknown command (create-user, reset-totp, hash-password, generate-key)");
            }
        } catch (RuntimeException e) {
            System.err.println("Error: " + e.getMessage());
            code = 1;
        }
        final int exit = code;
        System.exit(SpringApplication.exit(ctx, () -> exit));
    }

    private static String opt(ApplicationArguments a, String name) {
        if (!a.containsOption(name) || a.getOptionValues(name).isEmpty()) throw new IllegalArgumentException("missing --" + name);
        return a.getOptionValues(name).get(0);
    }
}
