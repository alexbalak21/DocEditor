package app.docedit.document;

import static org.assertj.core.api.Assertions.assertThat;

import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import java.util.TreeSet;
import java.util.concurrent.Callable;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;

import app.docedit.PostgresIT;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;

class NumberingIT extends PostgresIT {

    @Autowired NumberingService numbering;

    @Test
    void fortyConcurrentRequestsGiveFortyDistinctGaplessNumbers() throws Exception {
        LocalDate day = LocalDate.of(2031, 5, 17);
        ExecutorService pool = Executors.newFixedThreadPool(16);
        try {
            List<Callable<String>> jobs = new ArrayList<>();
            for (int i = 0; i < 40; i++) jobs.add(() -> numbering.next("invoice", day));
            Set<String> numbers = new TreeSet<>();
            for (Future<String> f : pool.invokeAll(jobs)) numbers.add(f.get());

            assertThat(numbers).hasSize(40);
            for (int n = 1; n <= 40; n++) assertThat(numbers).contains("INV-20310517-" + n);
        } finally {
            pool.shutdownNow();
        }
    }

    @Test
    void peekDoesNotReserveAndUnknownTypeFallsBackToInvoice() {
        LocalDate day = LocalDate.of(2031, 6, 1);
        assertThat(numbering.peek("quote", day)).isEqualTo("QUO-20310601-1");
        assertThat(numbering.peek("quote", day)).isEqualTo("QUO-20310601-1");
        assertThat(numbering.next("quote", day)).isEqualTo("QUO-20310601-1");
        assertThat(numbering.peek("quote", day)).isEqualTo("QUO-20310601-2");
        assertThat(numbering.next("whatever", day)).startsWith("INV-20310601-");
    }
}
