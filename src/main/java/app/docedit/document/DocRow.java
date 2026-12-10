package app.docedit.document;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.OffsetDateTime;

/** customerEnc / dataEnc are null for list queries (summary columns only). */
public record DocRow(long id, String type, String number, String status, LocalDate date, BigDecimal total,
                     String currency, String customerEnc, String dataEnc, Long convertedFromId,
                     OffsetDateTime createdAt, OffsetDateTime updatedAt) {
}
