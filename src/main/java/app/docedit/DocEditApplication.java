package app.docedit;

import java.security.SecureRandom;
import java.util.Base64;

import org.springframework.boot.WebApplicationType;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.context.properties.ConfigurationPropertiesScan;
import org.springframework.scheduling.annotation.EnableScheduling;

@SpringBootApplication
@ConfigurationPropertiesScan
@EnableScheduling
public class DocEditApplication {

    public static void main(String[] args) {
        String cmd = null;
        for (String a : args) {
            if (a.startsWith("--cmd=")) cmd = a.substring(6);
        }
        // Needs no config and no database: it is what you run to *get* the config.
        if ("generate-key".equals(cmd)) {
            SecureRandom rnd = new SecureRandom();
            byte[] appKey = new byte[32];
            byte[] jwtKey = new byte[48];
            rnd.nextBytes(appKey);
            rnd.nextBytes(jwtKey);
            System.out.println("APP_KEY=" + Base64.getEncoder().encodeToString(appKey));
            System.out.println("APP_SECRET_KEY=" + Base64.getEncoder().encodeToString(jwtKey));
            System.err.println("Back APP_KEY up separately: without it encrypted data cannot be read.");
            return;
        }
        SpringApplicationBuilder b = new SpringApplicationBuilder(DocEditApplication.class);
        if (cmd != null) b.web(WebApplicationType.NONE);   // other CLI commands: no HTTP server
        b.run(args);
    }
}
