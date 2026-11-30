package com.gardiropai.backend.entity;

import com.gardiropai.backend.enums.Category;
import com.gardiropai.backend.enums.ItemStatus;
import com.gardiropai.backend.enums.Season;
import jakarta.persistence.*;
import lombok.*;
import org.hibernate.annotations.DynamicUpdate;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;

import java.time.Instant;
import java.util.List;

//Kullanıcıların gardırobuna eklediği her bir kıyafet parçası bu sınıfta tutulur.
@Entity
@Table(name = "clothes")
@DynamicUpdate
@Data
@NoArgsConstructor
@AllArgsConstructor
@Builder
public class ClothingItem {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "user_id", nullable = false) // Veritabanındaki Foreign Key sütunu
    private User user;

    private String name;

    @Column(nullable = false, columnDefinition = "boolean default false")
    private boolean favorite;

    @Column(nullable = false, columnDefinition = "boolean default false")
    private boolean deleted;

    @Column(name = "image_url") //lokaldeki fotoğrafın linki
    private String imageUrl;

    private String backImageUrl;

    @Enumerated(EnumType.STRING) // Enum değerini veritabanına sayı (0,1) olarak değil, metin (UST_GIYIM) olarak kaydeder
    @Column(nullable = false)
    private Category category;

    @Column(name = "sub_category") // Örn: Gömlek, Pantolon, Bere
    private String subCategory;

    private String color; // Örn: Mavi, Siyah

    @Enumerated(EnumType.STRING)
    @Column(nullable = false)
    private Season season; // KIS, YAZ, SONBAHAR vb.

    @Column(name = "has_print")
    private Boolean hasPrint; // Baskılı mı düz mü?

    @Column(name = "user_rating") // Kullanıcının parçaya verdiği kişisel favori puanı (1-5)
    private Integer userRating;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false)
    private ItemStatus status; // TEMIZ veya KIRLI statüsü, yapay zeka filtresi için en kritik alan!

    @Column(name = "dirty_since")
    private Instant dirtySince;

    /**
     * Standart seçeneklerde (Dropdown) bulunmayan ekstra özellikleri tutmak için.
     * Geçerli JSON olarak saklanır (ör. ["fosforlu", "yırtık"]).
     */
    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "custom_tags", columnDefinition = "jsonb")
    private String customTags;

    //Buradan sonrasını Semih ekledi
    @ToString.Exclude
    @EqualsAndHashCode.Exclude
    @ManyToMany(mappedBy = "clothingItems")
    private List<Combine> combines;
}
