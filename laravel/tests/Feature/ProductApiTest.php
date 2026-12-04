<?php

namespace Tests\Feature;

use App\Models\Product;
use App\Models\Review;
use App\Models\Inventory;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Schema;
use Tests\TestCase;

class ProductApiTest extends TestCase
{
    use RefreshDatabase;

    public function test_can_get_products_with_reviews(): void
    {
        // Create products like the original app
        $product = Product::factory()->create([
            'title' => 'Plant Mood',
            'description' => 'The mood ring for plants.',
            'price' => 1550, // $15.50
        ]);

        // Create some reviews
        Review::factory()->create(['product_id' => $product->id, 'rating' => 5]);
        Review::factory()->create(['product_id' => $product->id, 'rating' => 4]);

        $response = $this->getJson('/api/products');

        $response->assertStatus(200)
                ->assertJsonCount(1)
                ->assertJsonPath('0.title', 'Plant Mood')
                ->assertJsonPath('0.price', 1550)
                ->assertJsonStructure([
                    '*' => [
                        'id',
                        'title',
                        'description',
                        'price',
                        'reviews' => [
                            '*' => [
                                'id',
                                'rating',
                                'description'
                            ]
                        ]
                    ]
                ]);
    }

    public function test_checkout_throws_exception_for_insufficient_inventory(): void
    {
        $product = Product::factory()->create();
        Inventory::factory()->create(['product_id' => $product->id, 'count' => 0]);

        $response = $this->postJson('/api/checkout', [
            'items' => [$product->id]
        ]);

        $response->assertStatus(500); // Exception should be thrown
    }

    public function test_checkout_succeeds_when_cart_has_enough_inventory(): void
    {
        $product = Product::factory()->create(['title' => 'Plant Mood']);
        $this->createCheckoutInventoryTable();
        DB::table('inventory')->insert([
            'sku' => 'SKU001',
            'count' => 10,
            'productid' => $product->id,
        ]);

        $response = $this->postJson('/api/checkout', [
            'cart' => [
                'items' => [['id' => $product->id, 'title' => 'Plant Mood']],
                'quantities' => [(string) $product->id => 1],
            ],
            'form' => ['email' => 'test@example.com'],
            'validate_inventory' => 'true',
        ]);

        $response->assertStatus(200)
                ->assertJson(['status' => 'success']);
    }

    public function test_checkout_fails_for_empty_cart(): void
    {
        $this->createCheckoutInventoryTable();

        $response = $this->postJson('/api/checkout', [
            'cart' => ['items' => [], 'quantities' => []],
            'form' => ['email' => 'test@example.com'],
            'validate_inventory' => 'true',
        ]);

        $response->assertStatus(500);
    }

    /**
     * The checkout endpoint queries the 'inventory' table of the shared demo
     * (Postgres) schema, which differs from the 'inventories' migration here.
     */
    private function createCheckoutInventoryTable(): void
    {
        Schema::create('inventory', function (Blueprint $table) {
            $table->id();
            $table->string('sku');
            $table->integer('count');
            $table->integer('productid');
        });
    }

    public function test_can_get_inventory_levels(): void
    {
        $product1 = Product::factory()->create();
        $product2 = Product::factory()->create();

        Inventory::factory()->create(['product_id' => $product1->id, 'count' => 10, 'sku' => 'SKU001']);
        Inventory::factory()->create(['product_id' => $product2->id, 'count' => 5, 'sku' => 'SKU002']);

        $response = $this->getJson('/api/inventory');

        $response->assertStatus(200)
                ->assertJsonCount(2)
                ->assertJsonStructure([
                    '*' => [
                        'id',
                        'sku',
                        'count',
                        'product_id'
                    ]
                ]);
    }

    public function test_handled_exception_endpoint(): void
    {
        $response = $this->getJson('/api/handled');

        $response->assertStatus(200);
        // Should return exception details but not crash
    }

    public function test_unhandled_exception_endpoint(): void
    {
        $response = $this->getJson('/api/unhandled');

        $response->assertStatus(500);
        // Should trigger an actual error (division by zero)
    }

    public function test_products_endpoint_returns_empty_when_no_products(): void
    {
        $response = $this->getJson('/api/products');

        $response->assertStatus(200)
                ->assertJson([]);
    }

    public function test_products_with_no_reviews(): void
    {
        $product = Product::factory()->create();

        $response = $this->getJson('/api/products');

        $response->assertStatus(200)
                ->assertJsonCount(1)
                ->assertJsonPath('0.reviews', []);
    }
}
