package demo;

import org.springframework.web.bind.annotation.*;
import demo.Order;

@RestController
@RequestMapping("/orders")
public class Orders {
    @GetMapping("/{id}")
    public Order find(@PathVariable Long id) {
        return new Order();
    }
}
