package br.edu.ifrn.chamados.model;

import com.fasterxml.jackson.annotation.JsonIgnore;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.FetchType;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.ManyToOne;
import jakarta.persistence.Table;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;
import org.springframework.security.core.GrantedAuthority;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.userdetails.UserDetails;

import java.util.Collection;
import java.util.List;

/**
 * Usuario do sistema: administrador, solicitante (servidor/aluno) ou tecnico de um setor.
 *
 * <p>O e-mail e unico e usado no login. A senha e gravada com BCrypt e nunca aparece
 * nas respostas da API. Somente usuarios do tipo {@link TipoUsuario#TECNICO} pertencem
 * a um {@link Setor}.</p>
 *
 * <p>A entidade implementa {@link UserDetails} para que o Spring Security consiga
 * autenticar o usuario diretamente, sem uma classe adaptadora.</p>
 */
@Entity
@Table(name = "usuarios")
@Getter
@Setter
@NoArgsConstructor
public class Usuario implements UserDetails {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(nullable = false, length = 120)
    private String nome;

    @Column(nullable = false, length = 160, unique = true)
    private String email;

    @Column(nullable = false, length = 30)
    private String matricula;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 20)
    private TipoUsuario tipo;

    /** Hash BCrypt da senha. Nunca e serializado em respostas. */
    @JsonIgnore
    @Column(nullable = false, length = 100)
    private String senha;

    /** Usuarios desativados pelo ADMIN nao conseguem autenticar. */
    @Column(nullable = false)
    private boolean ativo = true;

    /** Setor de lotacao. Nulo para solicitantes e administradores; obrigatorio para tecnicos. */
    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "setor_id")
    private Setor setor;

    public Usuario(String nome, String email, String matricula, TipoUsuario tipo, Setor setor) {
        this.nome = nome;
        this.email = email;
        this.matricula = matricula;
        this.tipo = tipo;
        this.setor = setor;
    }

    public boolean isTecnico() {
        return tipo != null && tipo.isTecnico();
    }

    public boolean isSolicitante() {
        return tipo != null && tipo.isSolicitante();
    }

    public boolean isAdmin() {
        return tipo != null && tipo.isAdmin();
    }

    /** Um tecnico esta lotado no setor informado? */
    public boolean pertenceAoSetor(Long setorId) {
        return setor != null && setorId != null && setor.getId().equals(setorId);
    }

    // ------------------------- UserDetails -------------------------

    @Override
    public Collection<? extends GrantedAuthority> getAuthorities() {
        return List.of(new SimpleGrantedAuthority("ROLE_" + tipo.name()));
    }

    @Override
    public String getPassword() {
        return senha;
    }

    @Override
    public String getUsername() {
        return email;
    }

    @Override
    public boolean isAccountNonExpired() {
        return true;
    }

    @Override
    public boolean isAccountNonLocked() {
        return true;
    }

    @Override
    public boolean isCredentialsNonExpired() {
        return true;
    }

    @Override
    public boolean isEnabled() {
        return ativo;
    }
}
