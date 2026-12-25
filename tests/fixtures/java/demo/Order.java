package demo;
import jakarta.persistence.*;

@Entity
@Table(name = "orders")
public class Order {
    @Id
    private Long id;

    @Column(name = "order_number", unique = true, nullable = false)
    private String number;
}
